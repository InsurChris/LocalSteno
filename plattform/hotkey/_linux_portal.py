"""Diktattaste über das GlobalShortcuts-Portal (Wayland), ohne besondere Rechte."""
import asyncio
import os
import threading
import uuid

def nur_globalshortcuts(xml_text):
    import xml.etree.ElementTree as ET
    from dbus_next.introspection import Node
    wurzel=ET.fromstring(xml_text)
    for kind in list(wurzel):
        if kind.tag!='interface' or kind.get('name')!='org.freedesktop.portal.GlobalShortcuts':
            wurzel.remove(kind)
    if not len(wurzel):
        raise RuntimeError('Das Portal bietet org.freedesktop.portal.GlobalShortcuts nicht an')
    return Node.parse(ET.tostring(wurzel,encoding='unicode'))

def _beschreibung(text):
    try:
        import sprache
        return sprache.tr(text)
    except Exception:
        return text

KUERZEL_DIKTAT=('diktat','Diktat: Taste halten, sprechen, loslassen','F9')
KUERZEL_LERNEN=('lernen','Diktat: aus der markierten Korrektur lernen','CTRL+F9')


def gnome_numlock_ergaenzen(app_id='io.github.localsteno.Diktat'):
    """Ziffernblock-Komma unter GNOME auch bei eingeschaltetem NumLock.

    GNOME speichert die beim Binden gedrückte Taste als KP_Delete (NumLock aus); mit NumLock
    an sendet dieselbe Taste KP_Decimal und das Kürzel greift nicht. Fehlt das Gegenstück,
    wird es ergänzt; wirksam ab der nächsten Sitzung.
    """
    import shutil
    import subprocess
    if not shutil.which('dconf'):
        return False
    pfad=f'/org/gnome/settings-daemon/global-shortcuts/{app_id}/shortcuts'
    try:
        alt=subprocess.run(['dconf','read',pfad],check=False,capture_output=True,text=True,timeout=5).stdout.strip()
    except (OSError,subprocess.SubprocessError):
        return False
    if not alt:
        return False
    neu=alt
    for a,b in (('KP_Delete','KP_Decimal'),('KP_Decimal','KP_Delete')):
        for mod in ('','<Control>'):
            if f"'{mod}{a}'" in neu and f"'{mod}{b}'" not in neu:
                neu=neu.replace(f"'{mod}{a}'",f"'{mod}{a}', '{mod}{b}'",1)
    if neu==alt:
        return False
    try:
        subprocess.run(['dconf','write',pfad,neu],timeout=5,check=True)
        return True
    except (OSError,subprocess.SubprocessError):
        return False


class Portal:
    FREIGABE_WARTEN_S=300
    async def _kuerzel_gebunden(self,request,api):
        try:
            daten=await request(api.call_list_shortcuts,self.session)
        except Exception:
            return False
        eintraege=daten.get('shortcuts') if isinstance(daten,dict) else None
        eintraege=getattr(eintraege,'value',eintraege) or []
        return any((e[0] if isinstance(e,(list,tuple)) and e else None)==KUERZEL_DIKTAT[0] for e in eintraege)
    def __init__(self,toggle,on_hinweis=None,on_druck=None,on_lernen=None):
        self.toggle=toggle; self.ready=threading.Event(); self.ok=False
        self.on_hinweis=on_hinweis; self.error=None
        self.on_druck=on_druck; self.on_lernen=on_lernen
        self.loop=None; self.bus=None; self.session=None; self._start_vorbei=False
        self._beendet=False
    def kuerzel(self):
        liste=[KUERZEL_DIKTAT]
        if self.on_lernen: liste.append(KUERZEL_LERNEN)
        return liste
    def _aktiviert(self,session,shortcut,timestamp=0,options=None):
        if session!=self.session: return
        if shortcut==KUERZEL_DIKTAT[0]:
            if self.on_druck: self.on_druck(True)
            else: self.toggle()
        elif shortcut==KUERZEL_LERNEN[0] and self.on_lernen:
            self.on_lernen()
    def _deaktiviert(self,session,shortcut,timestamp=0,options=None):
        if session!=self.session: return
        if shortcut==KUERZEL_DIKTAT[0] and self.on_druck:
            self.on_druck(False)
    @property
    def wartet(self):
        t=getattr(self,'thread',None)
        return bool(t and t.is_alive() and not self.ok and self.error is None)
    def _fehler(self,exc):
        self.error=f'{type(exc).__name__}: {exc}'
        text=f'Das Tastenkürzel-Portal ist nicht verfügbar oder die Freigabe wurde abgelehnt: {self.error}. Bitte ein System-Tastenkürzel für packaging/linux/diktat-toggle einrichten.'
        if self.on_hinweis: self.on_hinweis(text)
        else:
            import sys
            print(text,file=sys.stderr)
    def start(self):
        if not os.environ.get('DBUS_SESSION_BUS_ADDRESS'):
            self._fehler(RuntimeError('Die Adresse des Sitzungsbusses fehlt'))
            return False
        self.thread=threading.Thread(target=self._run,daemon=True)
        self.thread.start()
        self.ready.wait(8)
        if not self.ready.is_set():
            self._start_vorbei=True
            text='Das Tastenkürzel-Portal wartet auf die Freigabe im Dialog des Systems. Bis dahin gilt packaging/linux/diktat-toggle.'
            if self.on_hinweis: self.on_hinweis(text)
        return self.ok
    def _run(self):
        self.loop=asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        try:
            self.loop.run_until_complete(self._setup())
            if self.ok and not self._beendet: self.loop.run_forever()
        except (Exception,asyncio.CancelledError) as exc:
            self.ok=False
            if not self._beendet: self._fehler(exc)
        finally:
            self.ready.set()
            try:
                offen=[t for t in asyncio.all_tasks(self.loop) if not t.done()]
                for t in offen: t.cancel()
                if offen: self.loop.run_until_complete(asyncio.gather(*offen,return_exceptions=True))
            except Exception:
                pass
            if self.bus: self.bus.disconnect()
            self.loop.close()
    async def _app_anmelden(self,Message):
        """Meldet die App-Kennung an (xdg-desktop-portal ab 1.20).

        Ohne Kennung lehnen manche Desktops Tastenkürzel von Programmen ab, die nicht aus
        einem Flatpak stammen. Ältere Portale kennen den Aufruf nicht; das ist kein Fehler.
        """
        from plattform.autostart.linux import DIKTAT_APP_ID
        try:
            await self.bus.call(Message(
                destination='org.freedesktop.portal.Desktop',path='/org/freedesktop/portal/desktop',
                interface='org.freedesktop.host.portal.Registry',member='Register',
                signature='sa{sv}',body=[DIKTAT_APP_ID,{}]))
        except Exception:
            pass
    async def _setup(self):
        from dbus_next.aio import MessageBus
        from dbus_next import Variant, Message, MessageType
        self.bus=await MessageBus().connect()
        dest='org.freedesktop.portal.Desktop'; path='/org/freedesktop/portal/desktop'
        from plattform._absturzschutz import kurz_einsehbar
        gnome_numlock_ergaenzen()
        with kurz_einsehbar():
            await self._app_anmelden(Message)
            antwort=await self.bus.call(Message(destination=dest,path=path,interface='org.freedesktop.DBus.Introspectable',member='Introspect'))
        if antwort.message_type==MessageType.ERROR:
            raise RuntimeError(f'Portal-Beschreibung nicht lesbar: {antwort.error_name}')
        intro=nur_globalshortcuts(antwort.body[0])
        proxy=self.bus.get_proxy_object(dest,path,intro)
        api=proxy.get_interface('org.freedesktop.portal.GlobalShortcuts')
        async def request(method,*args,extra=None,warten=6):
            token='f'+uuid.uuid4().hex
            sender=self.bus.unique_name[1:].replace('.','_')
            req=f'/org/freedesktop/portal/desktop/request/{sender}/{token}'
            fut=self.loop.create_future()
            rule=f"type='signal',interface='org.freedesktop.portal.Request',member='Response',path='{req}'"
            def response(message):
                if message.message_type==MessageType.SIGNAL and message.path==req and message.interface=='org.freedesktop.portal.Request' and message.member=='Response':
                    if not fut.done(): fut.set_result(tuple(message.body))
            self.bus.add_message_handler(response)
            await self.bus.call(Message(destination='org.freedesktop.DBus',path='/org/freedesktop/DBus',interface='org.freedesktop.DBus',member='AddMatch',signature='s',body=[rule]))
            try:
                opts={'handle_token':Variant('s',token),**(extra or {})}
                await method(*args,opts)
                code,data=await asyncio.wait_for(fut,warten)
                if code: raise RuntimeError('Portal-Zustimmung fehlt')
                return data
            finally:
                self.bus.remove_message_handler(response)
                await self.bus.call(Message(destination='org.freedesktop.DBus',path='/org/freedesktop/DBus',interface='org.freedesktop.DBus',member='RemoveMatch',signature='s',body=[rule]))
        with kurz_einsehbar():
            result=await request(api.call_create_session,extra={'session_handle_token':Variant('s','s'+uuid.uuid4().hex)})
        self.session=result['session_handle'].value
        kuerzel=[[name,{'description':Variant('s',_beschreibung(text)),'preferred_trigger':Variant('s',vorschlag)}]
                 for name,text,vorschlag in self.kuerzel()]
        try:
            await request(api.call_bind_shortcuts,self.session,kuerzel,'',warten=self.FREIGABE_WARTEN_S)
        except asyncio.TimeoutError:
            if not await self._kuerzel_gebunden(request,api):
                raise
        self._api=api
        api.on_activated(self._aktiviert)
        if hasattr(api,'on_deactivated'): api.on_deactivated(self._deaktiviert)
        self.ok=True; self.ready.set()
        if self._start_vorbei and self.on_hinweis:
            self.on_hinweis('Das Tastenkürzel-Portal ist freigegeben; die Diktattaste läuft jetzt über das Portal.')
    def konfigurieren(self):
        """Öffnet den Systemdialog zum Ändern der Tasten (ConfigureShortcuts, Portal ab Version 2)."""
        loop=self.loop; api=getattr(self,'_api',None)
        if not (self.ok and loop and loop.is_running() and api and hasattr(api,'call_configure_shortcuts')):
            return False
        async def _k(): await api.call_configure_shortcuts(self.session,'',{})
        from plattform._absturzschutz import kurz_einsehbar
        try:
            with kurz_einsehbar():
                asyncio.run_coroutine_threadsafe(_k(),loop).result(timeout=5)
            return True
        except Exception:
            # GNOME 50 meldet ConfigureShortcuts als nicht umgesetzt; dann übernimmt der Aufrufer
            return False
    def stop(self):
        self._beendet=True
        loop=self.loop
        if loop and loop.is_running():
            def _ende():
                for t in asyncio.all_tasks(loop): t.cancel()
                loop.stop()
            try: loop.call_soon_threadsafe(_ende)
            except RuntimeError: pass
        if hasattr(self,'thread'): self.thread.join(timeout=2)
