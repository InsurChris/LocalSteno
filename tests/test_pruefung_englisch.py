"""Belegprüfung der Zusammenfassung erkennt erfundene Genehmigungen und Vereinbarungen auch englisch."""
import os
import sys
import unittest
from pathlib import Path

os.environ["TRANSKRIPT_STARTWEICHE"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import transkript_core as core  # noqa: E402

PROTOKOLL = "The rent will go up by 3 percent from July 1.\nA glazier will repair it by next Tuesday."


def codes(zusammenfassung, protokoll=PROTOKOLL):
    return core.validate_summary_before_acceptance(protokoll, zusammenfassung)["issues"]


class Englisch(unittest.TestCase):
    def test_erfundene_genehmigung_wird_verworfen(self):
        for satz in ("The landlord approved the paint costs.", "The budget was approved by the board.",
                     "Approval was granted for the repair.", "The landlord authorised the new window."):
            self.assertIn("APPROVAL_UNSUPPORTED", codes(satz), satz)

    def test_verneinte_oder_offene_genehmigung_bleibt(self):
        for satz in ("The landlord did not approve the paint.", "The paint was not approved.",
                     "Approval is still pending.", "We are waiting for approval from the board.",
                     "It is unclear whether the costs are approved."):
            self.assertEqual(codes(satz), [], satz)

    def test_belegte_genehmigung_bleibt(self):
        self.assertEqual(codes("The board approved the budget.", "Yes, the board approved the budget."), [])

    def test_erfundene_vereinbarung_wird_verworfen(self):
        for satz in ("Both sides agreed on a new rent.", "It was agreed that the rent rises."):
            self.assertIn("DECISION_STATE_OVERCLAIMED", codes(satz), satz)

    def test_keine_vereinbarung_bleibt(self):
        for satz in ("No concrete tasks agreed.", "Nothing was agreed yet.",
                     "The tenant hasn't agreed to the increase.", "Was a new rent agreed?"):
            self.assertEqual(codes(satz), [], satz)

    def test_typische_englische_zusammenfassung_bleibt(self):
        text = ("**Topics**\n*   **Rent Increase**: The other side stated that the rent will go up by "
                "3 percent from July 1.\n\n**Decisions**\n*   The other side explicitly stated they will "
                "not cover the paint for the hallway.\n\n**Agreements and next steps**\n*   Repair the "
                "broken window in the kitchen by next Tuesday (Owner: other side).\n\n**Open points**\n*   none")
        self.assertEqual(codes(text), [])
        self.assertEqual(codes("- [ ] fix the login bug — other side A — by Friday"), [])


class DeutschUnveraendert(unittest.TestCase):
    def test_deutsche_faelle(self):
        self.assertIn("APPROVAL_UNSUPPORTED", codes("Der Vermieter hat die Kosten genehmigt.", "Die Miete steigt."))
        self.assertEqual(codes("Die Kosten sind nicht genehmigt.", "Die Miete steigt."), [])


if __name__ == "__main__":
    unittest.main()
