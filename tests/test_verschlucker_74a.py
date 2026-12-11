"""Regressionstests für MLX-Qualitätsfelder, Satzzeichenschutz, Rettungs-Retry,
Vorschau-Sperre und Zahlenabweichungen mit beiden Lesarten.

Deckt alle fünf Bereiche direkt ab (ohne Modell, ohne Audiogerät, ohne Fenster):
  1. macOS-MLX-Qualitätsfelder in _MlxSegment (compression_ratio, avg_logprob,
     no_speech_prob) + optionales temperature-Durchreichen in MlxWhisperModel.
  2. Reine Satzzeichen ohne Wortinhalt ("!", ".", "?", "...", "—") in
     should_keep_segment, strip_hallucinations, reconcile_audio_candidate und
     process_transcription_candidate verwerfen; nie als KEEP oder Satz-Ersatz.
  3. Rettungs-Zweitlauf bei langem, lautem Audio (dauer >= 3 s, roh_peak >= 0.04)
     mit vad_filter=False, Stille-Polster und Temperatur-Fallback samt
     "(unklar)"-Kennzeichnung; "(unklar)" und "[oder ...]" aus
     _rueckblick_vorlagen entfernen.
  4. Transcriber._verarbeite gibt self.lock zwischen Hauptlauf und Gegenprobe
     frei, damit PartialWorker dazwischen zum Zug kommt.
  5. Zahlenabweichung in reconcile_audio_candidate zeigt beide Lesarten knapp an
     (z. B. "22.000 [oder 2.000] Euro (unklar)") ohne Verdoppelung identischer
     oder wertgleicher Zahlen.
"""
import io
import os
os.environ.setdefault("TRANSKRIPT_STARTWEICHE", "1")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import queue
import sys
import threading
import types
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import plattform.rechenwerk.macos as macos_rechenwerk  # noqa: E402
import transkript_core as core  # noqa: E402


def _fake_seg(text, compression_ratio=1.1, avg_logprob=-0.25, no_speech_prob=0.05):
    return types.SimpleNamespace(
        text=text,
        start=0.0,
        end=1.0,
        words=[],
        compression_ratio=compression_ratio,
        avg_logprob=avg_logprob,
        no_speech_prob=no_speech_prob,
    )


def _fake_info(language="de"):
    return types.SimpleNamespace(language=language, language_probability=0.99)


def _lautes_audio(sekunden, amplitude=0.35):
    """Synthetisches Sinus-Signal im RAM mit definiertem peak_rms > 0.2."""
    n = int(round(core.TARGET_RATE * sekunden))
    t = np.arange(n, dtype=np.float32) / float(core.TARGET_RATE)
    return (amplitude * np.sin(2.0 * np.pi * 440.0 * t)).astype(np.float32)


def _mini_transcriber(model, lock=None, initial_prompt="", diagnose_buf=None):
    """Minimaler Transcriber ohne Thread-Start für isolierte _verarbeite-Tests."""
    q = queue.Queue()
    tr = core.Transcriber(
        model=model,
        in_queue=q,
        stop_event=threading.Event(),
        language="de",
        lock=lock or threading.Lock(),
        min_rms=0.002,
        out_path=None,
        initial_prompt=initial_prompt,
        normalize=False,
    )
    tr._diagnose = diagnose_buf
    return tr


class TestMlxQualitaetsfelder(unittest.TestCase):
    def test_mlx_segment_uebernimmt_qualitaetsfelder(self):
        seg = macos_rechenwerk._MlxSegment({
            "text": " Hallo Welt. ",
            "start": 0.5,
            "end": 2.0,
            "compression_ratio": 2.9,
            "avg_logprob": -1.3,
            "no_speech_prob": 0.85,
        })
        self.assertEqual(seg.text, "Hallo Welt.")
        self.assertAlmostEqual(seg.compression_ratio, 2.9)
        self.assertAlmostEqual(seg.avg_logprob, -1.3)
        self.assertAlmostEqual(seg.no_speech_prob, 0.85)
        self.assertFalse(core.should_keep_segment(seg))

    def test_mlx_segment_gute_werte_bleiben_erhalten(self):
        seg = macos_rechenwerk._MlxSegment({
            "text": "Das ist ein normaler Satz.",
            "start": 0.0,
            "end": 2.0,
            "compression_ratio": 1.2,
            "avg_logprob": -0.25,
            "no_speech_prob": 0.04,
        })
        self.assertTrue(core.should_keep_segment(seg))

    def test_mlx_segment_fehlende_oder_none_felder_sind_none_und_sicher(self):
        seg = macos_rechenwerk._MlxSegment({"text": "Hallo.", "start": 0.0, "end": 1.0})
        self.assertIsNone(seg.compression_ratio)
        self.assertIsNone(seg.avg_logprob)
        self.assertIsNone(seg.no_speech_prob)
        self.assertTrue(core.should_keep_segment(seg))
        self.assertFalse(core.ist_erfundene_floskel("Tschüss.", seg.avg_logprob, 180.0))
        buf = io.StringIO()
        tr = _mini_transcriber(model=None, diagnose_buf=buf)
        tr._notiere("uebernommen", 1700000000.0, core.LOOPBACK_LABEL,
                    _lautes_audio(1.0), 0.004, "Hallo.", [seg], "", "de", roh_peak=0.2)
        self.assertIn("Hallo.", buf.getvalue())

    def test_notiere_und_floskel_sehen_echte_mlx_werte(self):
        seg = macos_rechenwerk._MlxSegment({
            "text": "Tschüss.",
            "start": 0.0,
            "end": 1.5,
            "compression_ratio": 1.45,
            "avg_logprob": -0.82,
            "no_speech_prob": 0.37,
        })
        self.assertTrue(core.ist_erfundene_floskel(seg.text, seg.avg_logprob, 200.0))
        buf = io.StringIO()
        tr = _mini_transcriber(model=None, diagnose_buf=buf)
        tr._notiere("uebernommen", 1700000000.0, core.LOOPBACK_LABEL,
                    _lautes_audio(1.5), 0.004, "Tschüss.", [seg], "", "de", roh_peak=0.2)
        zeile = buf.getvalue().strip().split("\t")
        self.assertEqual(zeile[8], "-0.820")
        self.assertEqual(zeile[9], "0.370")
        self.assertEqual(zeile[10], "1.450")

    def test_mlx_model_reicht_explizite_temperatur_durch(self):
        aufrufe = []
        fake = types.ModuleType("mlx_whisper")
        fake.transcribe = lambda audio, **kw: aufrufe.append(kw) or {
            "segments": [{
                "text": "Geretteter Satz.",
                "start": 0.0,
                "end": 2.0,
                "compression_ratio": 1.15,
                "avg_logprob": -0.3,
                "no_speech_prob": 0.02,
            }],
            "language": "de",
        }
        model = macos_rechenwerk.MlxWhisperModel("turbo")
        with mock.patch.dict(sys.modules, {"mlx_whisper": fake}):
            segs, _ = model.transcribe(
                np.ones(16000, dtype=np.float32),
                language="de",
                vad_filter=False,
                condition_on_previous_text=False,
                temperature=(0.2, 0.4),
            )
        self.assertEqual(aufrufe[-1].get("temperature"), (0.2, 0.4))
        self.assertEqual(len(segs), 1)
        self.assertAlmostEqual(segs[0].compression_ratio, 1.15)


class TestReineSatzzeichenUndAbgleich(unittest.TestCase):
    def test_reine_satzzeichen_werden_verworfen(self):
        for z in ("!", ".", "?", "...", "—", "! ?", "___", "  , ; :  "):
            with self.subTest(text=z):
                self.assertFalse(core.should_keep_segment(_fake_seg(z)))
                self.assertEqual(core.strip_hallucinations(z), "")
        self.assertEqual(core.strip_hallucinations("Vielen Dank. !"), "")
        self.assertFalse(core.is_hallucination_phrase(""))

    def test_ueberfilterung_gegenprobe_echte_kurztexte_bleiben(self):
        for ok in ("Ja.", "1.", "§ 19.", "Hm.", "Äh.", "... und dann weiter."):
            with self.subTest(text=ok):
                self.assertTrue(core.should_keep_segment(_fake_seg(ok)))
                self.assertEqual(core.strip_hallucinations(ok), ok)

    def test_reconcile_reines_satzzeichen_nie_als_keep_oder_ersatz(self):
        for haupt, kontrolle in (("!", ""), ("!", "!"), ("", "!"), ("...", ".")):
            with self.subTest(haupt=haupt, kontrolle=kontrolle):
                r = core.reconcile_audio_candidate(haupt, kontrolle)
                self.assertEqual(r["text"], "")
                self.assertNotEqual(r["text"], "!")

        r = core.reconcile_audio_candidate("Wir zahlen 22.000 Euro.", "!")
        self.assertEqual(r["decision"], "MARK_UNCLEAR")
        self.assertEqual(r["text"], "Wir zahlen 22.000 Euro. (unklar)")

        r_hm = core.reconcile_audio_candidate("Hm.", "!")
        self.assertEqual(r_hm, {"decision": "KEEP", "text": "Hm."})

    def test_process_transcription_candidate_verwirft_satzzeichen_trotz_prompt(self):
        r = core.process_transcription_candidate("!", "", "Das ist der laufende Prompt.")
        self.assertEqual(r["text"], "")


class TestRettungsRetryUndRueckblick(unittest.TestCase):
    def test_10s_lautes_audio_mit_ausrufezeichen_triggert_retry_und_rettet_satz(self):
        aufrufe = []

        class Modell:
            def transcribe(self, audio, **kw):
                aufrufe.append((len(audio), dict(kw)))
                if kw.get("vad_filter", True):
                    return [_fake_seg("!")], _fake_info("de")
                return [_fake_seg("Hier kommt der echte gerettete Satz.")], _fake_info("de")

        buf = io.StringIO()
        proto = io.StringIO()
        tr = _mini_transcriber(Modell(), initial_prompt="Musterwerk Nordstern", diagnose_buf=buf)
        audio = _lautes_audio(10.65, amplitude=0.35)
        self.assertGreater(core.peak_rms(audio), 0.2)

        tr._verarbeite(proto, (1700000000.0, core.LOOPBACK_LABEL, audio))

        self.assertEqual(len(tr.lines), 1)
        self.assertEqual(tr.lines[0][2], "Hier kommt der echte gerettete Satz. (unklar)")
        self.assertNotIn(": !", proto.getvalue())
        self.assertIn("Hier kommt der echte gerettete Satz. (unklar)", proto.getvalue())
        self.assertNotIn("(unklar)", tr._prompt_mit_rueckblick(core.LOOPBACK_LABEL))
        self.assertIn("Hier kommt der echte gerettete Satz.",
                      tr._prompt_mit_rueckblick(core.LOOPBACK_LABEL))

        retry_laenge, retry_kw = aufrufe[-1]
        self.assertIs(retry_kw["vad_filter"], False)
        self.assertIsNone(retry_kw["initial_prompt"])
        self.assertIs(retry_kw["condition_on_previous_text"], False)
        self.assertGreater(retry_laenge, len(audio))
        self.assertEqual(retry_laenge - len(audio),
                         int(round(core.TARGET_RATE * core.RETTUNG_STILLE_POLSTER_S)))
        self.assertIn("temperature", retry_kw)
        self.assertEqual(retry_kw["temperature"], core.RETTUNG_RETRY_TEMPERATUREN)
        self.assertIn(core.RETTUNG_RETRY_HINWEIS, buf.getvalue())

    def test_langes_lautes_audio_leer_nach_vad_wird_gerettet(self):
        aufrufe = []

        class Modell:
            def transcribe(self, audio, **kw):
                aufrufe.append(dict(kw))
                if kw.get("vad_filter", True):
                    return [], _fake_info("de")
                return [_fake_seg("Ohne Silero-VAD deutlich verstanden.")], _fake_info("de")

        proto = io.StringIO()
        tr = _mini_transcriber(Modell())
        tr._verarbeite(proto, (1700000000.0, core.LOOPBACK_LABEL, _lautes_audio(4.0)))
        self.assertEqual(len(tr.lines), 1)
        self.assertEqual(tr.lines[0][2], "Ohne Silero-VAD deutlich verstanden. (unklar)")
        self.assertIs(aufrufe[-1]["vad_filter"], False)

    def test_retry_defensiver_temperatur_fallback_tupel_und_ohne_param(self):
        audio = _lautes_audio(4.0)

        temps_a = []

        class FloatOnlyModell:
            def transcribe(self, a, **kw):
                t = kw.get("temperature")
                temps_a.append(t)
                if isinstance(t, (tuple, list)):
                    raise TypeError("temperature must be float")
                return [_fake_seg("Gerettet mit Float-Temperatur.")], _fake_info("de")

        tr_a = _mini_transcriber(FloatOnlyModell())
        self.assertEqual(
            tr_a._rettung_ohne_vad(audio, 0.2),
            "Gerettet mit Float-Temperatur. (unklar)",
        )
        self.assertEqual(temps_a, [(0.2, 0.4), 0.2])

        calls_b = []

        class OhneTempModell:
            def transcribe(self, a, language=None, beam_size=5, vad_filter=True,
                           condition_on_previous_text=False, initial_prompt=None):
                calls_b.append(vad_filter)
                return [_fake_seg("Gerettet ohne Temperatur-Parameter.")], _fake_info("de")

        tr_b = _mini_transcriber(OhneTempModell())
        self.assertEqual(
            tr_b._rettung_ohne_vad(audio, 0.2),
            "Gerettet ohne Temperatur-Parameter. (unklar)",
        )
        self.assertEqual(calls_b, [False])

    def test_gegenprobe_kein_retry_bei_kurzem_oder_leisem_audio(self):
        aufrufe = []

        class Modell:
            def transcribe(self, audio, **kw):
                aufrufe.append(dict(kw))
                return [_fake_seg("!")], _fake_info("de")

        tr = _mini_transcriber(Modell())
        tr._verarbeite(io.StringIO(), (1700000000.0, core.LOOPBACK_LABEL, _lautes_audio(1.0)))
        self.assertEqual(len(aufrufe), 1)
        self.assertEqual(tr.lines, [])

        aufrufe.clear()
        tr._verarbeite(io.StringIO(), (1700000010.0, core.LOOPBACK_LABEL,
                                       _lautes_audio(5.0, amplitude=0.007)))
        self.assertEqual(len(aufrufe), 1)
        self.assertEqual(tr.lines, [])

    def test_gegenprobe_retry_halluzination_wird_weiterhin_verworfen(self):
        class HalluModell:
            def transcribe(self, audio, **kw):
                if kw.get("vad_filter", True):
                    return [_fake_seg("!")], _fake_info("de")
                return [_fake_seg("Vielen Dank.")], _fake_info("de")

        tr = _mini_transcriber(HalluModell())
        tr._verarbeite(io.StringIO(), (1700000000.0, core.LOOPBACK_LABEL, _lautes_audio(5.0)))
        self.assertEqual(tr.lines, [])

    def test_rueckblick_vorlagen_entfernt_unklar_und_oder_marker(self):
        tr = _mini_transcriber(model=None, initial_prompt="Basis.")
        tr.lines = [
            ("18:34:50", core.LOOPBACK_LABEL,
             "Der Beitrag liegt bei 2.000 [oder 22.000] Euro. (unklar)"),
            ("18:34:55", core.LOOPBACK_LABEL, "(unklar)"),
            ("18:34:58", core.LOOPBACK_LABEL, "Wir prüfen das noch (unverständlich) morgen."),
            ("18:35:00", core.LOOPBACK_LABEL, "Das ist ein normaler Satz."),
        ]
        vorlagen = tr._rueckblick_vorlagen(core.LOOPBACK_LABEL)
        prompt = tr._prompt_mit_rueckblick(core.LOOPBACK_LABEL)
        self.assertNotIn("(unklar)", prompt)
        self.assertNotIn("[oder", prompt)
        self.assertNotIn("(unverständlich)", prompt)
        self.assertEqual(vorlagen, [
            "Der Beitrag liegt bei 2.000 Euro.",
            "Wir prüfen das noch morgen.",
            "Das ist ein normaler Satz.",
        ])


class TestVorschauLockFreigabe(unittest.TestCase):
    def test_lock_wird_zwischen_hauptlauf_und_gegenprobe_freigegeben(self):
        ereignisse = []

        class ProtokollLock:
            def __init__(self):
                self._innen = threading.Lock()
                self.gehalten = False

            def __enter__(self):
                self._innen.acquire()
                self.gehalten = True
                ereignisse.append("acquire")
                return self

            def __exit__(self, *exc):
                self.gehalten = False
                ereignisse.append("release")
                self._innen.release()

        lock = ProtokollLock()

        class Modell:
            def transcribe(self, audio, **kw):
                self.assert_gehalten = lock.gehalten
                rolle = "haupt" if kw.get("initial_prompt") is not None else "kontrolle"
                ereignisse.append(rolle)
                return [_fake_seg("Das ist ein klarer Satz.")], _fake_info("de")

        tr = _mini_transcriber(Modell(), lock=lock, initial_prompt="Musterwerk Nordstern")
        tr._verarbeite(io.StringIO(), (1700000000.0, core.LOOPBACK_LABEL, _lautes_audio(2.0)))

        self.assertEqual(ereignisse, [
            "acquire", "haupt", "release",
            "acquire", "kontrolle", "release",
        ])

    def test_partial_worker_kommt_zwischen_hauptlauf_und_gegenprobe_dran(self):
        lock = threading.Lock()
        haupt_gestartet = threading.Event()
        vorschau_wartet = threading.Event()
        vorschau_fertig = threading.Event()
        reihenfolge = []

        class SyncLock:
            def __init__(self):
                self._lock = lock
                self.transcriber_erwerbe = 0

            def __enter__(self):
                ist_vorschau = threading.current_thread().name == "PartialWorker"
                if ist_vorschau:
                    vorschau_wartet.set()
                else:
                    self.transcriber_erwerbe += 1
                    if self.transcriber_erwerbe == 2:
                        vorschau_fertig.wait(timeout=3.0)
                self._lock.acquire()
                return self

            def __exit__(self, *exc):
                self._lock.release()

        sync_lock = SyncLock()

        class Modell:
            def transcribe(self, audio, **kw):
                if threading.current_thread().name == "PartialWorker":
                    reihenfolge.append("vorschau")
                    vorschau_fertig.set()
                    return [_fake_seg("Vorschautext")], _fake_info("de")
                if kw.get("initial_prompt") is not None:
                    reihenfolge.append("haupt")
                    haupt_gestartet.set()
                    vorschau_wartet.wait(timeout=3.0)
                    return [_fake_seg("Das ist ein klarer Satz.")], _fake_info("de")
                reihenfolge.append("kontrolle")
                return [_fake_seg("Das ist ein klarer Satz.")], _fake_info("de")

        modell = Modell()
        pq = queue.Queue()
        vorschauen = []
        worker = core.PartialWorker(
            modell, pq, sync_lock, "de",
            on_partial=lambda lbl, txt: vorschauen.append((lbl, txt)),
        )
        worker.name = "PartialWorker"
        worker.start()
        try:
            tr = _mini_transcriber(modell, lock=sync_lock, initial_prompt="Musterwerk Nordstern")
            tr_thread = threading.Thread(
                target=tr._verarbeite,
                args=(io.StringIO(), (1700000000.0, core.LOOPBACK_LABEL, _lautes_audio(2.0))),
            )
            tr_thread.start()
            self.assertTrue(haupt_gestartet.wait(timeout=3.0))
            pq.put((core.MIC_LABEL, _lautes_audio(1.0)))
            tr_thread.join(timeout=5.0)
            self.assertFalse(tr_thread.is_alive())
            self.assertTrue(vorschau_fertig.wait(timeout=3.0))
        finally:
            pq.put(None)
            worker.join(timeout=3.0)

        self.assertEqual(reihenfolge, ["haupt", "vorschau", "kontrolle"])
        self.assertEqual(vorschauen, [(core.MIC_LABEL, "Vorschautext")])


class TestZahlenabweichungBeideLesarten(unittest.TestCase):
    def test_ziffernabweichung_zeigt_beide_lesarten(self):
        r1 = core.reconcile_audio_candidate(
            "Wir zahlen 2.000 Euro.", "Wir zahlen 22.000 Euro.")
        self.assertEqual(r1["decision"], "MARK_UNCLEAR")
        self.assertEqual(r1["text"], "Wir zahlen 22.000 [oder 2.000] Euro. (unklar)")

        r2 = core.reconcile_audio_candidate(
            "Wir zahlen 22.000 Euro.", "Wir zahlen 2.000 Euro.")
        self.assertEqual(r2["decision"], "MARK_UNCLEAR")
        self.assertEqual(r2["text"], "Wir zahlen 2.000 [oder 22.000] Euro. (unklar)")

    def test_zahlwort_und_skala_abweichung_zeigt_beide_lesarten(self):
        r1 = core.reconcile_audio_candidate(
            "Der Beitrag beträgt fünfzig Euro.", "Der Beitrag beträgt fünfzehn Euro.")
        self.assertEqual(r1["decision"], "MARK_UNCLEAR")
        self.assertEqual(r1["text"], "Der Beitrag beträgt fünfzehn [oder fünfzig] Euro. (unklar)")

        r2 = core.reconcile_audio_candidate(
            "Es geht um zwei Millionen Euro.", "Es geht um zwei Milliarden Euro.")
        self.assertEqual(r2["decision"], "MARK_UNCLEAR")
        self.assertEqual(r2["text"], "Es geht um zwei Milliarden [oder Millionen] Euro. (unklar)")

    def test_keine_verdoppelung_bei_identischen_oder_wertgleichen_zahlen(self):
        r = core.reconcile_audio_candidate(
            "Im Jahr 2026 zahlen Sie 22.000 Euro.",
            "Im Jahr 2026 zahlen Sie 2.000 Euro.",
        )
        self.assertEqual(r["decision"], "MARK_UNCLEAR")
        self.assertEqual(r["text"], "Im Jahr 2026 zahlen Sie 2.000 [oder 22.000] Euro. (unklar)")

        r_neg = core.reconcile_audio_candidate(
            "Das kostet 1.000 Euro und nicht 200 Euro.",
            "Das kostet 1000 Euro und 200 Euro.",
        )
        self.assertEqual(r_neg["decision"], "MARK_UNCLEAR")
        self.assertEqual(r_neg["text"], "Das kostet 1000 Euro und 200 Euro. (unklar)")

        r_gleich = core.reconcile_audio_candidate(
            "Betrag zweitausend Euro.", "Ganz anderer Satz 2.000 Euro.")
        self.assertEqual(r_gleich["decision"], "MARK_UNCLEAR")
        self.assertNotIn("[oder", r_gleich["text"])

        r_art = core.reconcile_audio_candidate(
            "Das gilt nicht für 1 Jahr.", "Das gilt für ein Jahr.")
        self.assertEqual(r_art["decision"], "MARK_UNCLEAR")
        self.assertNotIn("[oder", r_art["text"])

    def test_fehlende_zahl_in_kontrolle_wird_knapp_angehaengt(self):
        r = core.reconcile_audio_candidate("Nach 2 Jahren gilt das.", "Nach Jahren gilt das.")
        self.assertEqual(r["decision"], "MARK_UNCLEAR")
        self.assertEqual(r["text"], "Nach Jahren gilt das. [oder 2] (unklar)")


if __name__ == "__main__":
    unittest.main()
