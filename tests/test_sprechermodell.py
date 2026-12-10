"""Sprechermodell: nur die offizielle Datei mit bekannter Prüfsumme wird benutzt."""
import hashlib
import io
import json
import os
import re
import sys
import tempfile
import unittest
import urllib.request
from pathlib import Path
from unittest.mock import patch

os.environ["TRANSKRIPT_STARTWEICHE"] = "1"
WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WURZEL))

import transkript_core as core  # noqa: E402

ECHT = core._SPEAKER_MODEL_SHA256
ATTRAPPE = b"erfundene Modelldatei " * 1000


class Antwort(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class Pruefsumme(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p = patch.dict(os.environ, {"LOCALSTENO_DATEN": self.tmp.name})
        p.start()
        self.addCleanup(p.stop)
        self.aufrufe = []

    def _laden(self, daten, soll):
        def urlopen(req, timeout=None):
            self.aufrufe.append(req.full_url)
            return Antwort(daten)
        with patch.object(urllib.request, "urlopen", urlopen), \
                patch.object(core, "_SPEAKER_MODEL_SHA256", soll):
            return core.ensure_speaker_model()

    def test_festgelegte_quelle_und_pruefsumme(self):
        self.assertRegex(ECHT, r"^[0-9a-f]{64}$")
        self.assertEqual(ECHT, "78d4730ad5a6dc1ed86914e2d76c796c6bfc6852f558dd1cbb9b16abd3c3f672")
        self.assertTrue(core._SPEAKER_MODEL_URL.startswith(
            "https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models/"))
        self.assertTrue(core._SPEAKER_MODEL_URL.endswith("/" + core._SPEAKER_MODEL_NAME))

    def test_falsche_datei_wird_nicht_gespeichert(self):
        with self.assertRaises(RuntimeError):
            self._laden(ATTRAPPE, ECHT)
        self.assertFalse(any(Path(core.diar_model_dir()).iterdir()))

    def test_passende_datei_wird_gespeichert_und_wiederverwendet(self):
        soll = hashlib.sha256(ATTRAPPE).hexdigest()
        pfad = self._laden(ATTRAPPE, soll)
        self.assertEqual(Path(pfad).read_bytes(), ATTRAPPE)
        self._laden(b"", soll)
        self.assertEqual(len(self.aufrufe), 1)

    def test_alte_lokale_kopie_wird_ersetzt(self):
        alt = Path(core.diar_model_dir()) / core._SPEAKER_MODEL_NAME
        alt.parent.mkdir(parents=True, exist_ok=True)
        alt.write_bytes(b"aeltere Fassung " * 100000)
        soll = hashlib.sha256(ATTRAPPE).hexdigest()
        self._laden(ATTRAPPE, soll)
        self.assertEqual(len(self.aufrufe), 1)
        self.assertEqual(alt.read_bytes(), ATTRAPPE)


@unittest.skipUnless(os.environ.get("LOCALSTENO_NETZTEST") == "1", "nur mit LOCALSTENO_NETZTEST=1")
class Hersteller(unittest.TestCase):
    def test_release_nennt_dieselbe_pruefsumme(self):
        tag = re.search(r"/download/([^/]+)/", core._SPEAKER_MODEL_URL).group(1)
        req = urllib.request.Request(
            f"https://api.github.com/repos/k2-fsa/sherpa-onnx/releases/tags/{tag}",
            headers={"User-Agent": "test"})
        with urllib.request.urlopen(req, timeout=30) as r:
            assets = json.load(r)["assets"]
        datei = next(a for a in assets if a["name"] == core._SPEAKER_MODEL_NAME)
        self.assertEqual(datei["digest"], "sha256:" + ECHT)


if __name__ == "__main__":
    unittest.main()
