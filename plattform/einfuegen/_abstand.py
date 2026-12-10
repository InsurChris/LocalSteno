"""Setzt ein Leerzeichen zwischen vorhandenem Text und Diktat."""
OHNE_ABSTAND_NACH = '([{„"\'‚»'
OHNE_ABSTAND_VOR = '.,;:!?)]}…'


def mit_abstand(text, davor):
    if not text or not davor or davor.isspace() or davor in OHNE_ABSTAND_NACH:
        return text
    if text[0].isspace() or text[0] in OHNE_ABSTAND_VOR:
        return text
    return ' ' + text
