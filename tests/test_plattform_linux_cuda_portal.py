import os
os.environ['LOCALSTENO_TASTATUR_DIREKT']='0'  # Portal-Weg prüfen, unabhängig von der Gruppe input
os.environ['TRANSKRIPT_STARTWEICHE']='1'
os.environ['QT_QPA_PLATFORM']='offscreen'
import sys
import types
import unittest
from unittest.mock import patch


def _soundcard_attrappe(sink_id):
    sc=types.ModuleType('soundcard')
    sc.default_speaker=lambda: types.SimpleNamespace(id=sink_id)
    return sc


class OhnePactl(unittest.TestCase):
    def test_monitor_ohne_pactl_nimmt_soundcard(self):
        from plattform.audio.linux import monitor_name
        with patch('subprocess.run',side_effect=FileNotFoundError(2,'nicht gefunden','pactl')), \
             patch.dict(sys.modules,{'soundcard':_soundcard_attrappe('sink-attrappe')}):
            self.assertEqual(monitor_name(),'sink-attrappe.monitor')

    def test_loopback_index_ohne_pactl_und_ohne_sink_stuerzt_nicht(self):
        from plattform.audio.linux import default_loopback_index
        class Pa:
            def get_default_wasapi_loopback(self):
                raise FileNotFoundError(2,'nicht gefunden','pactl')
        self.assertIsNone(default_loopback_index(Pa()))

    def test_mit_pactl_unveraendert(self):
        from unittest.mock import Mock
        from plattform.audio.linux import monitor_name
        with patch('subprocess.run',return_value=Mock(stdout='sink-test\n')):
            self.assertEqual(monitor_name(),'sink-test.monitor')


class CudaBibliothekenAusPip(unittest.TestCase):
    def _baum(self, wurzel, namen):
        for komp, datei in namen:
            pfad=os.path.join(wurzel,'nvidia',komp,'lib')
            os.makedirs(pfad,exist_ok=True)
            open(os.path.join(pfad,datei),'wb').close()
        return types.SimpleNamespace(submodule_search_locations=[os.path.join(wurzel,'nvidia')])

    def test_laedt_cublas_und_cudnn_global_vor(self):
        import ctypes
        import tempfile
        from plattform.gpu.linux import register_cuda_dlls
        geladen=[]
        def cdll(pfad, mode=0):
            name=os.path.basename(pfad)
            if name=='libcublas.so.12' and 'libcublasLt.so.12' not in geladen:
                raise OSError('libcublasLt.so.12: cannot open shared object file')
            geladen.append(name)
            self.assertEqual(mode & ctypes.RTLD_GLOBAL, ctypes.RTLD_GLOBAL)
            return object()
        with tempfile.TemporaryDirectory() as tmp:
            spec=self._baum(tmp,[('cublas','libcublas.so.12'),('cublas','libcublasLt.so.12'),
                                 ('cudnn','libcudnn.so.9'),('cudnn','libcudnn_ops.so.9'),
                                 ('cudnn','liesmich.txt')])
            with patch('importlib.util.find_spec',return_value=spec), patch('ctypes.CDLL',side_effect=cdll):
                register_cuda_dlls()
        self.assertEqual(sorted(geladen),
                         ['libcublas.so.12','libcublasLt.so.12','libcudnn.so.9','libcudnn_ops.so.9'])

    def test_ohne_nvidia_pakete_still(self):
        from plattform.gpu.linux import register_cuda_dlls
        with patch('importlib.util.find_spec',return_value=None):
            self.assertIsNone(register_cuda_dlls())

    def test_requirements_nennen_cuda12_pakete(self):
        hier=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(hier,'requirements-cuda.txt'),encoding='utf-8') as f:
            text=f.read()
        self.assertIn('nvidia-cublas-cu12',text)
        self.assertIn('nvidia-cudnn-cu12',text)


_PORTAL_XML='''<node>
  <interface name="org.freedesktop.portal.GlobalShortcuts">
    <method name="CreateSession"><arg type="a{sv}" name="options" direction="in"/><arg type="o" name="handle" direction="out"/></method>
    <method name="BindShortcuts"><arg type="o" name="session_handle" direction="in"/><arg type="a(sa{sv})" name="shortcuts" direction="in"/><arg type="s" name="parent_window" direction="in"/><arg type="a{sv}" name="options" direction="in"/><arg type="o" name="request_handle" direction="out"/></method>
    <signal name="Activated"><arg type="o" name="session_handle"/><arg type="s" name="shortcut_id"/><arg type="t" name="timestamp"/><arg type="a{sv}" name="options"/></signal>
    <property type="u" name="version" access="read"/>
  </interface>
  <interface name="org.freedesktop.portal.PowerProfileMonitor">
    <property type="b" name="power-saver-enabled" access="read"/>
  </interface>
  <node name="request"/>
</node>'''


@unittest.skipIf(__import__('importlib.util').util.find_spec('dbus_next') is None,
                 'dbus_next fehlt (nur unter Linux)')
class PortalBeschreibungMitBindestrich(unittest.TestCase):
    def test_ganze_beschreibung_ist_fuer_dbus_next_ungueltig(self):
        from dbus_next.errors import InvalidMemberNameError
        from dbus_next.introspection import Node
        with self.assertRaises(InvalidMemberNameError):
            Node.parse(_PORTAL_XML)

    def test_nur_globalshortcuts_wird_gelesen(self):
        from plattform.hotkey._linux_portal import nur_globalshortcuts
        knoten=nur_globalshortcuts(_PORTAL_XML)
        self.assertEqual([i.name for i in knoten.interfaces],['org.freedesktop.portal.GlobalShortcuts'])
        self.assertIn('BindShortcuts',[m.name for m in knoten.interfaces[0].methods])

    def test_ohne_globalshortcuts_klare_meldung(self):
        from plattform.hotkey._linux_portal import nur_globalshortcuts
        with self.assertRaises(RuntimeError):
            nur_globalshortcuts('<node><interface name="org.freedesktop.portal.Settings"/></node>')


@unittest.skipIf(sys.platform == 'win32', 'AF_UNIX und os.getuid gibt es unter Windows nicht: nur unter Linux pruefbar')
class PortalFreigabeUndSocket(unittest.TestCase):
    def _taste(self, tmp):
        import types as _t
        from plattform.hotkey.linux import Diktattaste
        self._patches=[patch.dict('sys.modules',{'evdev':_t.SimpleNamespace(list_devices=lambda:[])}),
                       patch.dict(os.environ,{'XDG_RUNTIME_DIR':tmp})]
        for p in self._patches: p.start()
        self.addCleanup(lambda: [p.stop() for p in self._patches])
        return Diktattaste()

    def test_wartendes_portal_bleibt_am_leben(self):
        import tempfile
        from unittest.mock import Mock, PropertyMock
        with tempfile.TemporaryDirectory() as tmp, \
             patch('plattform.hotkey._linux_portal.Portal.start',return_value=False), \
             patch('plattform.hotkey._linux_portal.Portal.wartet',new_callable=PropertyMock,return_value=True,create=True), \
             patch('plattform.hotkey._linux_portal.Portal.stop') as stop:
            taste=self._taste(tmp)
            self.assertTrue(taste.start())
            self.assertEqual(taste.backend,'socket')
            stop.assert_not_called()
            taste.stop()
            stop.assert_called_once()

    def test_bindshortcuts_wartet_auf_den_dialog(self):
        from plattform.hotkey._linux_portal import Portal
        self.assertGreaterEqual(getattr(Portal,'FREIGABE_WARTEN_S',6),60)

    def test_verwaister_socket_wird_ersetzt(self):
        import socket as so
        import tempfile
        with tempfile.TemporaryDirectory() as tmp, \
             patch('plattform.hotkey._linux_portal.Portal.start',return_value=False):
            pfad=os.path.join(tmp,'localsteno-diktat.sock')
            tot=so.socket(so.AF_UNIX,so.SOCK_STREAM); tot.bind(pfad); tot.close()
            taste=self._taste(tmp)
            self.assertTrue(taste.start())
            self.assertEqual(taste.backend,'socket')
            taste.stop()

    def test_lebender_socket_wird_nicht_uebernommen(self):
        import socket as so
        import tempfile
        with tempfile.TemporaryDirectory() as tmp, \
             patch('plattform.hotkey._linux_portal.Portal.start',return_value=False):
            pfad=os.path.join(tmp,'localsteno-diktat.sock')
            lebt=so.socket(so.AF_UNIX,so.SOCK_STREAM); lebt.bind(pfad); lebt.listen(1)
            try:
                taste=self._taste(tmp)
                self.assertFalse(taste.start())
                self.assertTrue(os.path.exists(pfad))
            finally:
                lebt.close()


if __name__=='__main__':
    unittest.main()
