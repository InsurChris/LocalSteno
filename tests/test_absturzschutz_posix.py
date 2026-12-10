import os
import sys
import unittest
from unittest import mock

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if WURZEL not in sys.path:
    sys.path.insert(0, WURZEL)

from plattform import _absturzschutz as schutz

EXIT_ADRESSE = 0x7F00DEAD
SIGNALE_LINUX = {"SIGQUIT": 3, "SIGILL": 4, "SIGTRAP": 5, "SIGABRT": 6, "SIGBUS": 7,
                 "SIGFPE": 8, "SIGSEGV": 11, "SIGXCPU": 24, "SIGSYS": 31}
SIGNALE_MACOS = {"SIGQUIT": 3, "SIGILL": 4, "SIGTRAP": 5, "SIGABRT": 6, "SIGBUS": 10,
                 "SIGFPE": 8, "SIGSEGV": 11, "SIGXCPU": 24, "SIGSYS": 12}
PFLICHT = ("SIGSEGV", "SIGABRT", "SIGBUS", "SIGILL", "SIGFPE")


class _Resource:
    RLIMIT_CORE = 4

    def __init__(self, fehler=None):
        self.grenze = (-1, -1)
        self.fehler = fehler
        self.aufrufe = []

    def setrlimit(self, art, wert):
        self.aufrufe.append((art, wert))
        if self.fehler:
            raise self.fehler
        self.grenze = tuple(wert)

    def getrlimit(self, art):
        return self.grenze


class _Libc:
    def __init__(self, mit_prctl=True, sig_err=(), wirft=()):
        self.dumpable = 1
        self.signale = {}
        self.prctl_aufrufe = []
        self.signal_aufrufe = []
        self.sig_err = set(sig_err)
        self.wirft = set(wirft)
        if mit_prctl:
            self.prctl = self._prctl

    def _prctl(self, option, arg2=0, *rest):
        self.prctl_aufrufe.append((option, arg2))
        if option == 4:
            self.dumpable = arg2
            return 0
        if option == 3:
            return self.dumpable
        return -1

    def signal(self, nummer, handler):
        self.signal_aufrufe.append((nummer, handler))
        if nummer in self.wirft:
            raise OSError("SYNTHETISCH")
        if nummer in self.sig_err:
            return -1
        alt = self.signale.get(nummer, 0)
        self.signale[nummer] = handler
        return alt

    def faulthandler_einschalten(self):
        for nummer in self._faulthandler_nummern:
            self.signale[nummer] = FAULTHANDLER_ADRESSE


FAULTHANDLER_ADRESSE = 0x7F00FA17


def _exit_fehlt(_libc):
    raise AttributeError("_exit nicht aufloesbar (SYNTHETISCH)")


class _Umgebung:
    def __init__(self, test, plattform, signale, libc, resource, exit_adresse=None):
        self.test = test
        libc._faulthandler_nummern = [signale[n] for n in PFLICHT if n in signale]
        self.patches = [
            mock.patch.object(schutz.sys, "platform", plattform),
            mock.patch.object(schutz, "_resource_modul", lambda: resource),
            mock.patch.object(schutz, "_libc", lambda: libc),
            mock.patch.object(schutz, "_exit_adresse",
                              exit_adresse or (lambda _libc: EXIT_ADRESSE)),
            mock.patch.object(schutz, "_signalnummern", lambda: dict(signale)),
            mock.patch.object(schutz, "_signalstand", {}, create=True),
        ]

    def __enter__(self):
        for p in self.patches:
            p.start()
        return self

    def __exit__(self, *a):
        for p in reversed(self.patches):
            p.stop()


class TestKerndumpSchutzLinux(unittest.TestCase):

    def lauf(self, libc=None, resource=None):
        libc = libc or _Libc()
        resource = resource or _Resource()
        with _Umgebung(self, "linux", SIGNALE_LINUX, libc, resource):
            ergebnis = schutz.einschalten()
            aktiv = schutz.aktiv()
        return ergebnis, aktiv, libc, resource

    def test_kerndump_grenze_null(self):
        _, _, _, resource = self.lauf()
        self.assertIn((_Resource.RLIMIT_CORE, (0, 0)), resource.aufrufe)

    def test_prozess_nicht_abbildbar(self):
        _, _, libc, _ = self.lauf()
        self.assertIn((4, 0), libc.prctl_aufrufe)
        self.assertEqual(libc.dumpable, 0)

    def test_fatale_signale_enden_ueber_exit(self):
        _, _, libc, _ = self.lauf()
        for name in PFLICHT:
            self.assertEqual(libc.signale.get(SIGNALE_LINUX[name]), EXIT_ADRESSE, name)

    def test_aktiv_meldet_den_schutz(self):
        ergebnis, aktiv, _, _ = self.lauf()
        self.assertTrue(aktiv)
        self.assertTrue(ergebnis)

    def test_eine_schicht_faellt_aus_die_anderen_stehen(self):
        _, aktiv, libc, _ = self.lauf(resource=_Resource(fehler=OSError("SYNTHETISCH")))
        self.assertEqual(libc.signale.get(SIGNALE_LINUX["SIGSEGV"]), EXIT_ADRESSE)
        self.assertEqual(libc.dumpable, 0)
        self.assertFalse(aktiv, "ohne Grenze 0 darf aktiv() nicht 'an' melden")


    def test_sig_err_wird_nicht_als_gesetzt_gezaehlt(self):
        libc = _Libc()
        libc.signal = lambda nummer, handler: -1
        ergebnis, _, _, _ = self.lauf(libc=libc)
        self.assertEqual(ergebnis["signale"], 0)


class TestSitzungsstartPrueftDenSchutz(unittest.TestCase):

    def test_warnung_wenn_schutz_aus(self):
        import transkript_core as core
        s = core.TranscriptSession(object(), 0)
        meldungen = []
        s.on_error = lambda quelle, text: meldungen.append((quelle, text))
        with mock.patch.object(schutz, "einschalten") as ein, \
                mock.patch.object(schutz, "aktiv", return_value=False), \
                mock.patch.object(core.pyaudio, "PyAudio", side_effect=RuntimeError("STOPP")):
            with self.assertRaises(RuntimeError):
                s.start()
        ein.assert_called()
        self.assertTrue(any(q == "Abbildschutz" for q, _ in meldungen), meldungen)

    def test_keine_warnung_wenn_schutz_steht(self):
        import transkript_core as core
        s = core.TranscriptSession(object(), 0)
        meldungen = []
        s.on_error = lambda quelle, text: meldungen.append((quelle, text))
        with mock.patch.object(schutz, "einschalten"), \
                mock.patch.object(schutz, "aktiv", return_value=True), \
                mock.patch.object(core.pyaudio, "PyAudio", side_effect=RuntimeError("STOPP")):
            with self.assertRaises(RuntimeError):
                s.start()
        self.assertEqual(meldungen, [])


class TestKerndumpSchutzMacos(unittest.TestCase):

    def lauf(self):
        libc, resource = _Libc(mit_prctl=False), _Resource()
        with _Umgebung(self, "darwin", SIGNALE_MACOS, libc, resource):
            ergebnis = schutz.einschalten()
            aktiv = schutz.aktiv()
        return ergebnis, aktiv, libc, resource

    def test_grenze_null_und_signale_ohne_prctl(self):
        ergebnis, aktiv, libc, resource = self.lauf()
        self.assertIn((_Resource.RLIMIT_CORE, (0, 0)), resource.aufrufe)
        for name in PFLICHT:
            self.assertEqual(libc.signale.get(SIGNALE_MACOS[name]), EXIT_ADRESSE, name)
        self.assertTrue(aktiv)
        self.assertTrue(ergebnis)


class TestAbbildschutzTextAusserhalbWindows(unittest.TestCase):

    def test_gui_meldet_an_statt_strich(self):
        import transkript_gui as gui
        with mock.patch.object(schutz, "aktiv", return_value=True):
            self.assertEqual(gui.abbildschutz_text(), "an")
        with mock.patch.object(schutz, "aktiv", return_value=False):
            self.assertEqual(gui.abbildschutz_text(), "AUS")


def _sitzung_starten():
    import transkript_core as core
    s = core.TranscriptSession(object(), 0)
    meldungen = []
    s.on_error = lambda quelle, text: meldungen.append((quelle, text))
    with mock.patch.object(core.pyaudio, "PyAudio", side_effect=RuntimeError("STOPP")):
        try:
            s.start()
        except RuntimeError:
            pass
    return meldungen


class TestAktivSiehtDieSignalschicht(unittest.TestCase):

    def lauf(self, plattform="linux", libc=None, signale=None, exit_adresse=None):
        signale = signale or (SIGNALE_LINUX if plattform == "linux" else SIGNALE_MACOS)
        libc = libc or _Libc(mit_prctl=(plattform == "linux"))
        with _Umgebung(self, plattform, signale, libc, _Resource(), exit_adresse):
            schutz.einschalten()
            return schutz.aktiv()

    def test_linux_sig_err_fuer_alle(self):
        self.assertFalse(self.lauf(libc=_Libc(sig_err=SIGNALE_LINUX.values())))

    def test_linux_sig_err_nur_sigsegv(self):
        self.assertFalse(self.lauf(libc=_Libc(sig_err=[SIGNALE_LINUX["SIGSEGV"]])))

    def test_linux_exit_nicht_aufloesbar(self):
        self.assertFalse(self.lauf(exit_adresse=_exit_fehlt))

    def test_macos_sig_err_fuer_alle(self):
        libc = _Libc(mit_prctl=False, sig_err=SIGNALE_MACOS.values())
        self.assertFalse(self.lauf("darwin", libc=libc))

    def test_macos_exit_nicht_aufloesbar(self):
        self.assertFalse(self.lauf("darwin", exit_adresse=_exit_fehlt))

    def test_sitzungsstart_warnt_bei_ausgefallener_signalschicht(self):
        libc = _Libc(sig_err=SIGNALE_LINUX.values())
        with _Umgebung(self, "linux", SIGNALE_LINUX, libc, _Resource()):
            schutz.einschalten()
            meldungen = _sitzung_starten()
        self.assertTrue(any(q == "Abbildschutz" for q, _ in meldungen), meldungen)

    def test_kontrolle_linux_alles_steht(self):
        self.assertTrue(self.lauf())

    def test_kontrolle_macos_alles_steht(self):
        self.assertTrue(self.lauf("darwin"))

    def test_kontrolle_sitzungsstart_still_wenn_alles_steht(self):
        libc = _Libc()
        with _Umgebung(self, "linux", SIGNALE_LINUX, libc, _Resource()):
            schutz.einschalten()
            meldungen = _sitzung_starten()
        self.assertEqual(meldungen, [])

    def test_linux_sig_err_nur_sigsys_kein_pflichtsignal(self):
        self.assertFalse(self.lauf(libc=_Libc(sig_err=[SIGNALE_LINUX["SIGSYS"]])))

    def test_linux_signal_wirft_fuer_sigbus(self):
        self.assertFalse(self.lauf(libc=_Libc(wirft=[SIGNALE_LINUX["SIGBUS"]])))

    def test_macos_sig_err_nur_sigbus(self):
        libc = _Libc(mit_prctl=False, sig_err=[SIGNALE_MACOS["SIGBUS"]])
        self.assertFalse(self.lauf("darwin", libc=libc))

    def test_linux_pflichtsignal_unbekannt(self):
        ohne_segv = {n: v for n, v in SIGNALE_LINUX.items() if n != "SIGSEGV"}
        self.assertFalse(self.lauf(signale=ohne_segv))

    def test_programmstartzeile_aus_bei_ausgefallener_signalschicht(self):
        import transkript_gui as gui
        libc = _Libc(sig_err=SIGNALE_LINUX.values())
        with _Umgebung(self, "linux", SIGNALE_LINUX, libc, _Resource()):
            schutz.einschalten()
            self.assertEqual(gui.abbildschutz_text(), "AUS")


class TestErneutesEinschaltenLaesstSignaleStehen(unittest.TestCase):

    def reihenfolge(self, plattform="linux", sitzungen=1):
        signale = SIGNALE_LINUX if plattform == "linux" else SIGNALE_MACOS
        libc = _Libc(mit_prctl=(plattform == "linux"))
        resource = _Resource()
        with _Umgebung(self, plattform, signale, libc, resource):
            schutz.einschalten()
            libc.faulthandler_einschalten()
            vorher = len(libc.signal_aufrufe)
            for _ in range(sitzungen):
                _sitzung_starten()
            aktiv = schutz.aktiv()
        return libc.signal_aufrufe[vorher:], libc, resource, signale, aktiv

    def test_linux_import_faulthandler_sitzung(self):
        danach, libc, _, signale, aktiv = self.reihenfolge()
        self.assertEqual(danach, [], "Sitzungsstart setzt Signale nach faulthandler erneut")
        for name in PFLICHT:
            self.assertEqual(libc.signale[signale[name]], FAULTHANDLER_ADRESSE, name)
        self.assertTrue(aktiv)

    def test_macos_import_faulthandler_sitzung(self):
        danach, libc, _, signale, _ = self.reihenfolge("darwin")
        self.assertEqual(danach, [])
        self.assertEqual(libc.signale[signale["SIGSEGV"]], FAULTHANDLER_ADRESSE)

    def test_linux_drei_sitzungen(self):
        danach, _, _, _, _ = self.reihenfolge(sitzungen=3)
        self.assertEqual(danach, [])

    def test_kontrolle_erster_aufruf_setzt_alle(self):
        libc = _Libc()
        with _Umgebung(self, "linux", SIGNALE_LINUX, libc, _Resource()):
            schutz.einschalten()
        self.assertEqual(sorted(n for n, _ in libc.signal_aufrufe), sorted(SIGNALE_LINUX.values()))
        self.assertTrue(all(h == EXIT_ADRESSE for _, h in libc.signal_aufrufe))

    def test_kontrolle_grenze_und_dumpable_werden_erneut_gesetzt(self):
        _, libc, resource, _, _ = self.reihenfolge()
        self.assertEqual(resource.aufrufe.count((_Resource.RLIMIT_CORE, (0, 0))), 2)
        self.assertEqual(libc.prctl_aufrufe.count((4, 0)), 2)

    def test_nur_gescheitertes_signal_wird_nachgesetzt(self):
        libc = _Libc(sig_err=[SIGNALE_LINUX["SIGSEGV"]])
        with _Umgebung(self, "linux", SIGNALE_LINUX, libc, _Resource()):
            schutz.einschalten()
            aktiv_vorher = schutz.aktiv()
            libc.sig_err.clear()
            vorher = len(libc.signal_aufrufe)
            schutz.einschalten()
            danach = libc.signal_aufrufe[vorher:]
            aktiv = schutz.aktiv()
        self.assertEqual(danach, [(SIGNALE_LINUX["SIGSEGV"], EXIT_ADRESSE)])
        self.assertFalse(aktiv_vorher)
        self.assertTrue(aktiv)

    def test_grenze_von_bibliothek_geaendert_wird_wieder_null(self):
        resource = _Resource()
        libc = _Libc()
        with _Umgebung(self, "linux", SIGNALE_LINUX, libc, resource):
            schutz.einschalten()
            resource.grenze = (-1, -1)
            self.assertFalse(schutz.aktiv())
            schutz.einschalten()
            self.assertEqual(resource.grenze, (0, 0))
            self.assertTrue(schutz.aktiv())

    def test_diktat_ruft_einschalten_nicht_erneut(self):
        import ast
        pfad = os.path.join(WURZEL, "diktat", "diktat.py")
        with open(pfad, encoding="utf-8") as f:
            baum = ast.parse(f.read())
        namen = []
        for knoten in ast.walk(baum):
            if isinstance(knoten, ast.Call):
                f = knoten.func
                namen.append(f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", ""))
        self.assertIn("absturz_spuren_legen", namen, "Messkette: Aufruf nicht gefunden")
        self.assertEqual(namen.count("einschalten"), 0)
        self.assertEqual(namen.count("TranscriptSession"), 0)


if __name__ == "__main__":
    unittest.main()
