import ctypes
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import nemotron_session as ns


@unittest.skipUnless(os.name == 'nt', 'Windows venv process tree')
class ProcessTreeTests(unittest.TestCase):
    def check_stop(self, deadline):
        original_popen = subprocess.Popen
        launched, errors = [], []
        cancel = threading.Event()
        with tempfile.TemporaryDirectory() as folder:
            marker = pathlib.Path(folder) / 'pid.txt'
            helper = pathlib.Path(folder) / 'nemotron_nachlauf.py'
            helper.write_text(
                'import os,time,pathlib\n'
                f'pathlib.Path({str(marker)!r}).write_text(str(os.getpid()))\n'
                'time.sleep(60)\n', encoding='utf-8')

            def start(*args, **kwargs):
                proc = original_popen(*args, **kwargs)
                launched.append(proc)
                return proc

            def call():
                try:
                    ns.run_helper(bytearray(32), cancel, timeout=2 if deadline else 20)
                except Exception as exc:
                    errors.append(type(exc))

            with patch.object(ns, '__file__', str(pathlib.Path(folder) / 'session.py')), \
                 patch.object(ns, 'nemotron_paths', return_value=(sys.executable, str(helper))), \
                 patch.object(ns.subprocess, 'Popen', side_effect=start):
                worker = threading.Thread(target=call, daemon=True)
                worker.start()
                limit = time.monotonic() + 5
                child_pid = None
                while time.monotonic() < limit:
                    try:
                        child_pid = int(marker.read_text())
                        break
                    except (OSError, ValueError):
                        time.sleep(.02)
                self.assertIsNotNone(child_pid, 'helper startup positive control')
                if not deadline:
                    cancel.set()
                worker.join(5)
                returned = not worker.is_alive()
                kernel = ctypes.WinDLL('kernel32', use_last_error=True)
                kernel.OpenProcess.restype = ctypes.c_void_p
                kernel.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
                kernel.CloseHandle.argtypes = [ctypes.c_void_p]
                handle = kernel.OpenProcess(0x100000, False, child_pid)
                alive = bool(handle and kernel.WaitForSingleObject(handle, 5000) == 258)
                if handle:
                    kernel.CloseHandle(handle)
                try:
                    if alive:
                        cleanup = original_popen(
                            ['taskkill.exe', '/PID', str(child_pid), '/T', '/F'],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            creationflags=ns.CREATE_NO_WINDOW)
                        cleanup.wait(timeout=5)
                    for proc in launched:
                        if proc.poll() is None:
                            proc.kill()
                    worker.join(5)
                finally:
                    self.assertTrue(returned, 'abort/deadline hung on a venv child pipe')
                    self.assertFalse(alive, f'interpreter survived helper stop: {errors}')
                self.assertEqual(errors, [TimeoutError if deadline else InterruptedError])

    def test_cancel_reaps_real_venv_interpreter(self):
        self.check_stop(False)

    def test_deadline_reaps_real_venv_interpreter(self):
        self.check_stop(True)


if __name__ == '__main__':
    unittest.main()
