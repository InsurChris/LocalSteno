"""Die Prüfung der Zusammenfassung kennt keine fest eingebauten Einzelfälle, nur allgemeine Regeln.

Feste Werte wie ein bestimmtes Alter oder ein bestimmter Betrag fangen nur einen einzigen Fall und verwerfen
richtige Zusammenfassungen. Ob eine Zahl im Protokoll steht, prüft die allgemeine Zahlenprüfung. Alle Texte
sind frei erfunden."""
import os
import sys
import unittest
from pathlib import Path

os.environ["TRANSKRIPT_STARTWEICHE"] = "1"
WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WURZEL))

import transkript_core as core  # noqa: E402


class RichtigeZusammenfassungBleibt(unittest.TestCase):
    def pruefe(self, protokoll, zusammenfassung):
        r = core.validate_summary_before_acceptance(protokoll, zusammenfassung)
        self.assertTrue(r["accepted"], r)

    def test_zeitraum_mit_zahl(self):
        self.pruefe("Das Problem habe ich seit 16 Jahren.", "Das Problem besteht seit 16 Jahren.")

    def test_betrag_eines_bausteins(self):
        self.pruefe("Das Zusatzmodul kostet im Monat 55 Euro.", "Das Zusatzmodul kostet 55 Euro im Monat.")

    def test_grenze_mit_zwei_betraegen(self):
        self.pruefe("Ab 3.000 Euro Umsatz gibt es 2.250 Euro Zuschuss.",
                    "Ab 3.000 Euro Umsatz gibt es einen Zuschuss von 2.250 Euro.")

    def test_vereinbarter_betrag(self):
        self.pruefe("Monatlich 79,55 Euro, so ist die Gebühr jetzt vereinbart.",
                    "Vereinbarte Gebühr: monatlich 79,55 Euro.")


class AllgemeinePruefungBleibt(unittest.TestCase):
    def test_unbelegte_zahl_wird_gemeldet(self):
        r = core.validate_summary_before_acceptance("Die Gebühr liegt bei 60 Euro.", "Die Gebühr liegt bei 55 Euro.")
        self.assertIn("UNSUPPORTED_NUMBER", r["warnings"])

    def test_unbelegte_vereinbarung_bleibt_hart(self):
        r = core.validate_summary_before_acceptance("Die Gebühr wurde besprochen; die Entscheidung ist offen.",
                                                    "Die Gebühr wurde vereinbart.")
        self.assertFalse(r["accepted"])
        self.assertIn("DECISION_STATE_OVERCLAIMED", r["issues"])

    def test_keine_festen_werte_in_der_pruefung(self):
        import inspect
        quelle = inspect.getsource(core.audit_summary_semantics) + inspect.getsource(core._asserts_agreement)
        for wert in ("16", "55", "79", "000", "250"):
            self.assertNotIn(wert, quelle, f"fester Wert {wert} in der semantischen Prüfung")
        for code in ("AGE_DURATION_CONFLATION", "COMPONENT_PRICE_MISATTRIBUTED", "INCOME_LIMIT_RELATION_WRONG"):
            self.assertNotIn(code, (WURZEL / "transkript_core.py").read_text(encoding="utf-8"))
        self.assertNotIn("Preiszuordnung", core.RETRY_INSTRUCTION_HINT)


if __name__ == "__main__":
    unittest.main()
