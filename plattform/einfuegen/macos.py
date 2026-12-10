"""Einfügen unter macOS."""
import os
import sys
import time


def _pasteboard():
    from AppKit import NSPasteboard, NSPasteboardTypeString
    return NSPasteboard.generalPasteboard(), NSPasteboardTypeString


def zwischenablage_schreiben(text):
    try:
        pb, typ = _pasteboard()
        pb.clearContents()
        pb.setString_forType_(str(text), typ)
        return True
    except Exception:
        return False


def zwischenablage_lesen():
    try:
        pb, typ = _pasteboard()
        return pb.stringForType_(typ) or None
    except Exception:
        return None


def zwischenablage_stand():
    try:
        from AppKit import NSPasteboard
        return int(NSPasteboard.generalPasteboard().changeCount())
    except Exception:
        return 0


def zwischenablage_sichern():
    sicherung = []
    try:
        pb, _typ = _pasteboard()
        for item in (pb.pasteboardItems() or []):
            for t in (item.types() or []):
                daten = item.dataForType_(t)
                if daten is not None:
                    sicherung.append((str(t), daten))
    except Exception:
        pass
    return sicherung, []


def zwischenablage_zuruecksetzen(sicherung, nur_wenn_stand=None):
    if not sicherung:
        return False
    if nur_wenn_stand is not None and zwischenablage_stand() != nur_wenn_stand:
        return False
    try:
        from AppKit import NSPasteboard
        pb = NSPasteboard.generalPasteboard()
        pb.clearContents()
        for typ, daten in sicherung:
            pb.setData_forType_(daten, typ)
        return True
    except Exception:
        return False


def zwischenablage_leeren(nur_wenn_stand=None):
    if nur_wenn_stand is not None and zwischenablage_stand() != nur_wenn_stand:
        return False
    try:
        from AppKit import NSPasteboard
        NSPasteboard.generalPasteboard().clearContents()
        return True
    except Exception:
        return False


def _bedienungshilfen():
    try:
        from ApplicationServices import AXIsProcessTrusted
        return bool(AXIsProcessTrusted())
    except Exception:
        return False


def _macos_hauptversion():
    try:
        import platform
        erste = (platform.mac_ver()[0] or '').strip().split('.')[0]
        return int(erste) if erste.isdigit() else 0
    except Exception:
        return 0


def _bedienungshilfen_text():
    from plattform._macos_hinweise import app_name
    name = app_name()
    if _macos_hauptversion() >= 27:
        seite = 'Gerätesteuerung und Datenzugriff'
        return ('Für das Einfügen braucht ' + name + ' die Erlaubnis '
                '„' + seite + '“ (bis macOS 26 „Bedienungshilfen“). Bitte unter '
                'Systemeinstellungen → Datenschutz & Sicherheit → ' + seite + ' → ' + name
                + ' den Schalter einschalten (' + name + ' steht dort jetzt); ' + name
                + ' startet sich danach selbst neu.')
    return ('Für das Einfügen braucht ' + name + ' die Erlaubnis '
            '„Bedienungshilfen“. Bitte unter Systemeinstellungen → '
            'Datenschutz & Sicherheit → Bedienungshilfen → ' + name
            + ' den Schalter einschalten (' + name + ' steht dort jetzt); ' + name + ' startet sich '
            'danach selbst neu. Ab macOS 27 heißt die Seite „Gerätesteuerung und '
            'Datenzugriff“.')


_bedienungshilfen_angefragt = False


def _bedienungshilfen_anfragen():
    global _bedienungshilfen_angefragt
    if _bedienungshilfen_angefragt:
        return False
    _bedienungshilfen_angefragt = True
    try:
        from ApplicationServices import (AXIsProcessTrustedWithOptions,
                                         kAXTrustedCheckOptionPrompt)
        return bool(AXIsProcessTrustedWithOptions({kAXTrustedCheckOptionPrompt: True}))
    except Exception:
        return False


def _bedienungshilfen_hinweis():
    from plattform._macos_hinweise import melden
    _bedienungshilfen_anfragen()
    melden(_bedienungshilfen_text())


def vordergrundfenster():
    try:
        from AppKit import NSWorkspace
        app = NSWorkspace.sharedWorkspace().frontmostApplication()
        return app or None
    except Exception:
        return None


def ist_eigenes_programm(app):
    """True, wenn `app` dieses Programm selbst ist (Menuepunkt „Korrektur aus Markierung lernen“)."""
    try:
        return int(app.processIdentifier()) == os.getpid()
    except Exception:
        return False


def _app_name(app):
    try:
        return str(app.localizedName() or app.bundleIdentifier() or "")
    except Exception:
        return ""


def fensterklasse(app):
    try:
        return str(app.bundleIdentifier() or "")
    except Exception:
        return ""


def prozessname(app):
    try:
        return str(app.localizedName() or "")
    except Exception:
        return ""


def ist_terminal(klasse, exe):
    return False


def fenster_lebt(app):
    try:
        return bool(app and not app.isTerminated())
    except Exception:
        return False


def hole_fenster_nach_vorn(app):
    if not fenster_lebt(app):
        return False
    try:
        from AppKit import NSApplicationActivateIgnoringOtherApps
        app.activateWithOptions_(NSApplicationActivateIgnoringOtherApps)
        return True
    except Exception:
        return False


def _warte_bis_vorn(zielfenster, frist_s=0.3, schritt_s=0.02):
    try:
        ziel_pid = int(zielfenster.processIdentifier())
    except Exception:
        return False
    ende = time.monotonic() + frist_s
    while True:
        vorn = vordergrundfenster()
        try:
            if vorn is not None and int(vorn.processIdentifier()) == ziel_pid:
                return True
        except Exception:
            pass
        if time.monotonic() >= ende:
            return False
        time.sleep(schritt_s)


def modifier_loslassen():
    return []


def modifier_wiederherstellen(gehalten):
    pass


def _cmd_taste(keycode):
    from Quartz import (CGEventCreateKeyboardEvent, CGEventPost,
                        kCGHIDEventTap, kCGEventFlagMaskCommand)
    from Quartz import CGEventSetFlags
    runter = CGEventCreateKeyboardEvent(None, keycode, True)
    CGEventSetFlags(runter, kCGEventFlagMaskCommand)
    CGEventPost(kCGHIDEventTap, runter)
    rauf = CGEventCreateKeyboardEvent(None, keycode, False)
    CGEventSetFlags(rauf, kCGEventFlagMaskCommand)
    CGEventPost(kCGHIDEventTap, rauf)


from plattform.einfuegen._abstand import (
    OHNE_ABSTAND_NACH as _OHNE_ABSTAND_NACH, OHNE_ABSTAND_VOR as _OHNE_ABSTAND_VOR,
    mit_abstand)


abstand_grund = None


def _fokusfeld(zielfenster, AXUIElementCreateApplication, AXUIElementCreateSystemWide,
               AXUIElementCopyAttributeValue):
    pid = int(zielfenster.processIdentifier())
    codes = []
    fehler, feld = AXUIElementCopyAttributeValue(
        AXUIElementCreateApplication(pid), 'AXFocusedUIElement', None)
    if not fehler and feld is not None:
        return feld, None
    codes.append(f"app{fehler}")
    fehler, feld = AXUIElementCopyAttributeValue(
        AXUIElementCreateSystemWide(), 'AXFocusedUIElement', None)
    if not fehler and feld is not None:
        try:
            from ApplicationServices import AXUIElementGetPid
            ok, feld_pid = AXUIElementGetPid(feld, None)
            if ok == 0 and int(feld_pid) != pid:
                return None, "+".join(codes + ["fremd"])
        except Exception:
            pass
        return feld, None
    codes.append(f"sys{fehler}")
    return None, "+".join(codes)


def _zeichen_vor_cursor(zielfenster):
    global abstand_grund
    abstand_grund = None
    try:
        from ApplicationServices import (AXUIElementCreateApplication,
                                         AXUIElementCreateSystemWide,
                                         AXUIElementCopyAttributeValue,
                                         AXUIElementCopyParameterizedAttributeValue,
                                         AXValueGetValue, AXValueCreate,
                                         kAXValueCFRangeType)
        feld, grund = _fokusfeld(zielfenster, AXUIElementCreateApplication,
                                 AXUIElementCreateSystemWide, AXUIElementCopyAttributeValue)
        if feld is None:
            abstand_grund = "kein_fokus_" + (grund or "?")
            return None
        fehler, auswahl = AXUIElementCopyAttributeValue(feld, 'AXSelectedTextRange', None)
        if fehler or auswahl is None:
            abstand_grund = f"keine_auswahl{fehler or ''}"
            return None
        ok, bereich = AXValueGetValue(auswahl, kAXValueCFRangeType, None)
        ort = bereich[0] if isinstance(bereich, tuple) else bereich.location
        if not ok:
            abstand_grund = "bereich_unlesbar"
            return None
        if ort <= 0:
            abstand_grund = "textanfang"
            return None
        vorher = AXValueCreate(kAXValueCFRangeType, (ort - 1, 1))
        fehler, zeichen = AXUIElementCopyParameterizedAttributeValue(
            feld, 'AXStringForRange', vorher, None)
        if fehler or not zeichen:
            abstand_grund = f"zeichen_unlesbar{fehler or ''}"
            return None
        abstand_grund = "ok"
        return str(zeichen)[-1:]
    except Exception as fehler:
        abstand_grund = "fehler_" + type(fehler).__name__
        return None


def einfuegen(text, zielfenster):
    if not text:
        return "LEER"
    if not fenster_lebt(zielfenster):
        zwischenablage_schreiben(text)
        return "ZIEL_WEG"
    if not _bedienungshilfen():
        _bedienungshilfen_hinweis()
        zwischenablage_schreiben(text)
        return "FOKUS_VERWEIGERT"
    if not hole_fenster_nach_vorn(zielfenster):
        zwischenablage_schreiben(text)
        return "FOKUS_VERWEIGERT"
    _warte_bis_vorn(zielfenster)
    text = mit_abstand(text, _zeichen_vor_cursor(zielfenster))
    sicherung = _RUECKGABE.vorher()
    if not zwischenablage_schreiben(text):
        return "ZWISCHENABLAGE_BLOCKIERT"
    try:
        _cmd_taste(9)
    except Exception:
        return "TASTENDRUCK_FEHLGESCHLAGEN"
    _RUECKGABE.spaeter(sicherung)
    return "OK"


def markierung_kopieren(zielfenster, warte_ms=800):
    if not fenster_lebt(zielfenster):
        return None, "ZIEL_WEG"
    if not _bedienungshilfen():
        _bedienungshilfen_hinweis()
        return None, "FOKUS_VERWEIGERT"
    sicherung, _ = zwischenablage_sichern()
    vorher = zwischenablage_stand()
    try:
        _cmd_taste(8)
    except Exception:
        return None, "TASTENDRUCK_FEHLGESCHLAGEN"
    ende = time.monotonic() + warte_ms / 1000.0
    while zwischenablage_stand() == vorher and time.monotonic() < ende:
        time.sleep(0.02)
    if zwischenablage_stand() == vorher:
        return None, "NICHTS_MARKIERT"
    text = None
    for _ in range(10):
        text = zwischenablage_lesen()
        if text:
            break
        time.sleep(0.03)
    nach = zwischenablage_stand()
    if sicherung:
        zwischenablage_zuruecksetzen(sicherung, nur_wenn_stand=nach)
    else:
        zwischenablage_leeren(nur_wenn_stand=nach)
    return (text or None), ("OK" if text else "KEIN_TEXT")


class Macos:
    def binde(self, name, namensraum):
        return globals()[name]

    def modul(self):
        return sys.modules[__name__]


from plattform.einfuegen._zurueck import Rueckgabe as _Rueckgabe
# README: Nach dem Diktat steht wieder in der Zwischenablage, was vorher darin war.
_RUECKGABE = _Rueckgabe(lambda: zwischenablage_sichern()[0], zwischenablage_stand,
                        zwischenablage_zuruecksetzen, zwischenablage_leeren)
