from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os
import sys
import tempfile
import threading
import subprocess
import time
import unittest
import ast
from types import SimpleNamespace
from unittest import mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'diktat'))
import diktat_lernen as lernen


class TestLernenTransaktion(unittest.TestCase):
    def test_getrennte_prozesse_behalten_beide_regeln(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); target=root/'synthetische_regeln.txt'; target.write_bytes(b'')
            environment=dict(os.environ,LOCALAPPDATA=str(root/'runtime'))
            processes=[]
            try:
                for own,other,wrong,right in [('a','b','Zorgax','Zorgat'),('b','a','Yorgax','Yorgat')]:
                    command=[sys.executable,'-B',str(Path(__file__).resolve()),'--worker',str(target),str(root/(own+'.flag')),str(root/(other+'.flag')),wrong,right]
                    processes.append(subprocess.Popen(command,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=environment,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)))
                for process in processes:
                    stdout,stderr=process.communicate(timeout=5)
                    self.assertEqual(process.returncode,0,'synthetic child failed')
                    self.assertEqual(stderr,b'')
            finally:
                for process in processes:
                    if process.poll() is None:
                        process.kill()
                        process.communicate(timeout=2)
            text=target.read_text(encoding='utf-8')
            self.assertIn('Zorgax = Zorgat',text)
            self.assertIn('Yorgax = Yorgat',text)

    def test_defekte_liste_wird_beim_lernen_nicht_ueberschrieben(self):
        path=Path(__file__).resolve().parents[1]/'diktat/diktat.py'
        tree=ast.parse(path.read_text(encoding='utf-8-sig'))
        method=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='korrekturen_uebernehmen')
        env={'lernen':lernen,'core':SimpleNamespace(NAME_CORRECTIONS=[]),'notiere':lambda message:None}
        exec(compile(ast.Module(body=[method],type_ignores=[]),str(path),'exec'),env)
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); target=root/'synthetische_regeln.txt'; target.write_bytes(b'\xff\n')
            messages=[]; reloaded=[]
            owner=SimpleNamespace(korrekturdatei_fachbegriffe=lambda:str(target),korrekturdatei_personennamen=lambda:str(root/'andere.txt'),korrekturen_neu_laden=lambda:reloaded.append(True),_melde_kurz=messages.append)
            pair=SimpleNamespace(falsch='Zorgax',richtig='Zorgat')
            with mock.patch.dict(os.environ,{'LOCALAPPDATA':str(root/'runtime')}),mock.patch.dict(sys.modules,{'diktat_oberflaeche':SimpleNamespace(ZIEL_PERSONENNAME='person')}):
                result=env['korrekturen_uebernehmen'](owner,[(pair,'fach')])
            self.assertEqual(result,0)
            self.assertEqual(target.read_bytes(),b'\xff\n')
            self.assertEqual(reloaded,[])
            self.assertEqual(messages,['Korrekturliste konnte nicht geschrieben werden'])

    def test_parallel_eingetragene_regeln_bleiben_beide_erhalten(self):
        real_open=open
        barrier=threading.Barrier(2)
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); target=root/'synthetische_regeln.txt'
            target.write_bytes(b'')
            class SnapshotReader:
                def __init__(self,file): self.file=file
                def __enter__(self): return self
                def __exit__(self,*args): self.file.close()
                def read(self):
                    data=self.file.read()
                    try:
                        barrier.wait(timeout=0.2)
                    except threading.BrokenBarrierError:
                        pass
                    return data
            def opened(path,mode='r',*args,**kwargs):
                file=real_open(path,mode,*args,**kwargs)
                return SnapshotReader(file) if Path(path)==target and mode=='rb' else file
            with mock.patch.dict(os.environ,{'LOCALAPPDATA':str(root/'runtime')}),mock.patch('builtins.open',opened):
                with ThreadPoolExecutor(max_workers=2) as pool:
                    futures=[pool.submit(lernen.paare_eintragen,str(target),[pair]) for pair in [('Zorgax','Zorgat'),('Yorgax','Yorgat')]]
                    for future in futures:
                        future.result(timeout=3)
            text=target.read_text(encoding='utf-8')
            self.assertIn('Zorgax = Zorgat',text)
            self.assertIn('Yorgax = Yorgat',text)

    def test_verschiedene_listen_sperren_sich_nicht(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); erste=root/'liste_a.txt'; zweite=root/'liste_b.txt'
            def attempt():
                with lernen._paare_sperre(str(zweite),timeout=0.5):
                    return 'frei'
            with mock.patch.dict(os.environ,{'LOCALAPPDATA':str(root/'runtime')}),lernen._paare_sperre(str(erste)):
                with ThreadPoolExecutor(max_workers=1) as pool:
                    self.assertEqual(pool.submit(attempt).result(timeout=2),'frei')

    def test_sperre_hat_endlichen_timeout(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); target=root/'synthetische_regeln.txt'
            def attempt():
                with lernen._paare_sperre(str(target),timeout=0.05):
                    return 'unexpected'
            with mock.patch.dict(os.environ,{'LOCALAPPDATA':str(root/'runtime')}),lernen._paare_sperre(str(target)):
                with ThreadPoolExecutor(max_workers=1) as pool:
                    future=pool.submit(attempt)
                    with self.assertRaises(TimeoutError):
                        future.result(timeout=1)
            self.assertFalse(target.exists())

    def test_sequenziell_bleibt_dublettenpruefung_erhalten(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); target=root/'synthetische_regeln.txt'
            with mock.patch.dict(os.environ,{'LOCALAPPDATA':str(root/'runtime')}):
                first=lernen.paare_eintragen(str(target),[('Zorgax','Zorgat')])
                second=lernen.paare_eintragen(str(target),[('Zorgax','Zorgat')])
            self.assertEqual(len(first[0]),1)
            self.assertEqual(len(second[0]),0)
            self.assertEqual(len(second[1]),1)
            self.assertEqual(target.read_text(encoding='utf-8').count('Zorgax = Zorgat'),1)


def _synthetic_worker(target,own,other,wrong,right):
    target,own,other=Path(target),Path(own),Path(other)
    real_open=open
    class Reader:
        def __init__(self,file): self.file=file
        def __enter__(self): return self
        def __exit__(self,*args): self.file.close()
        def read(self):
            value=self.file.read()
            own.touch()
            deadline=time.monotonic()+0.5
            while not other.exists() and time.monotonic()<deadline:
                time.sleep(0.01)
            return value
    def opened(path,mode='r',*args,**kwargs):
        file=real_open(path,mode,*args,**kwargs)
        return Reader(file) if Path(path)==target and mode=='rb' else file
    with mock.patch('builtins.open',opened):
        lernen.paare_eintragen(str(target),[(wrong,right)])


if __name__=='__main__':
    if len(sys.argv)>1 and sys.argv[1]=='--worker':
        _synthetic_worker(*sys.argv[2:])
    else:
        unittest.main()
