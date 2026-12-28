from contextlib import contextmanager
import io
import json
from pathlib import Path
import secrets
import threading
import time
from types import SimpleNamespace
from urllib.parse import quote
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from PIL import Image
import pytest

from yaa_lite.remote.desktop import WindowsDesktop, DesktopError
from yaa_lite.remote.desktop_agent import run_desktop_task
from yaa_lite.remote.files import RemoteFiles, FileError
from yaa_lite.remote.mobile import MobileServer
from yaa_lite.remote.service import RemoteAssistant
from yaa_lite.storage.db import ChatDB
from yaa_lite.config import Settings


@pytest.fixture
def desktop(monkeypatch):
    desktop=WindowsDesktop(lambda: True)
    events=[]
    user=SimpleNamespace(GetForegroundWindow=lambda: 42, GetSystemMetrics=lambda index: (1920,1080)[index],
                         SetCursorPos=lambda x,y: events.append(('position',x,y)) or True)
    @contextmanager
    def session():yield user
    monkeypatch.setattr(desktop,'_session',session)
    monkeypatch.setattr(desktop,'_check',lambda: None)
    monkeypatch.setattr(desktop,'_send',lambda user,**data: events.append(data))
    desktop._frames['frame']=(1920,1080,time.monotonic())
    return desktop,events


def test_normalized_click_uses_observed_monitor_and_rejects_stale_frame(desktop):
    control,events=desktop
    control.input({'action':'click','frame_id':'frame','x':.5,'y':1})
    assert events==[('position',960,1079),{'flags':2},{'flags':4}]
    control._frames['frame']=(1920,1080,time.monotonic()-20)
    with pytest.raises(DesktopError,match='قديمة'):
        control.input({'action':'click','frame_id':'frame','x':.5,'y':.5})
    assert len(events)==3


@pytest.mark.parametrize('value',[float('nan'),float('inf'),-.1,1.1,True,'0.5'])
def test_invalid_coordinates_never_inject_input(desktop,value):
    control,events=desktop
    with pytest.raises(DesktopError):control.input({'action':'click','frame_id':'frame','x':value,'y':0})
    assert events==[]


def test_arabic_and_surrogate_unicode_and_shortcuts_release_keys(desktop):
    control,events=desktop
    control.input({'action':'text','text':'أ😀'})
    encoded='أ😀'.encode('utf-16-le')
    assert [e['key'] for e in events[::2]]==[int.from_bytes(encoded[i:i+2],'little') for i in range(0,len(encoded),2)]
    assert [e['flags'] for e in events]==[4,6]*3
    events.clear();control.input({'action':'keys','keys':['CTRL','L']})
    assert events==[{'key':17},{'key':76},{'key':76,'flags':2},{'key':17,'flags':2}]
    with pytest.raises(DesktopError):control.input({'action':'keys','keys':['arbitrary command']})


def test_frame_preserves_monitor_geometry_while_bounding_image(desktop,monkeypatch):
    from PIL import ImageGrab
    control,_=desktop
    monkeypatch.setattr(ImageGrab,'grab',lambda **kwargs: Image.new('RGB',(1920,1080)))
    result=control.frame()
    assert result['screen_width']==1920 and result['width']==1280
    assert result['frame_id'] in control._frames
    assert result['image_b64']


def test_file_scope_symlink_and_existing_file_protection(tmp_path):
    shared=tmp_path/'shared';shared.mkdir()
    files=RemoteFiles(shared)
    outside=tmp_path/'outside';outside.mkdir();(outside/'secret.txt').write_text('secret')
    try:(shared/'escape').symlink_to(outside,target_is_directory=True)
    except OSError:pass
    for path in ('../outside/secret.txt','/etc/passwd','C:/secret','folder\\file'):
        with pytest.raises((FileError,FileNotFoundError)):files.resolve(path)
    if (shared/'escape').exists():
        assert not files.listing()['entries']
        with pytest.raises(FileError):files.resolve('escape/secret.txt')
    source=tmp_path/'incoming';source.write_bytes(b'\x00binary\xff')
    assert files.import_file(source,'','sample.bin')['ok']
    assert (shared/'sample.bin').read_bytes()==source.read_bytes()
    with pytest.raises(FileError):files.import_file(source,'','sample.bin')
    with pytest.raises(FileError):files.import_file(source,'','../../escape')
    assert not list(shared.glob('.yaa-upload-*'))


def test_ai_loop_observes_after_click_and_stops_before_unapproved_extra_actions():
    calls=[]
    control=SimpleNamespace(cancel=threading.Event(),observe=lambda: {'window':'browser','elements':[{'id':'real-id','name':'Search'}]},
                            click_element=lambda identifier: calls.append(identifier) or {'ok':True})
    class Runtime:
        n=0
        def native_turn(self,profile,messages,**kwargs):
            self.n+=1
            if self.n==1:
                assert 'real-id' in str(messages)
                return {'tool_calls':[{'name':'click_element','arguments':{'id':'real-id'},'id':'one'}]}
            assert 'observation' in messages[-1]['content']
            return {'content':'The search field was selected.'}
    assert 'selected' in run_desktop_task(Runtime(),control,'select search',lambda message:None)
    assert calls==['real-id']
    class CancelRuntime:
        def native_turn(self,*args,**kwargs):
            control.cancel.set()
            return {'tool_calls':[{'name':'click_element','arguments':{'id':'real-id'}}]}
    run_desktop_task(CancelRuntime(),control,'select search',lambda message:None)
    assert calls==['real-id']


@pytest.fixture
def computer_server(tmp_path):
    settings=Settings(remote_desktop_enabled=True,remote_ai_enabled=True,remote_files_root=str(tmp_path))
    db=ChatDB(tmp_path/'db.sqlite')
    handler=RemoteAssistant(db,settings,None,SimpleNamespace(),lambda *args,**kwargs:None,tmp_path/'state',controller=SimpleNamespace())
    calls=[]
    handler.desktop=SimpleNamespace(frame=lambda:{'frame_id':'screen','image_b64':'test','width':100,'height':50},
        input=lambda value:calls.append(value),cancel=threading.Event(),close=lambda:None)
    token=secrets.token_urlsafe(32)
    server=MobileServer(token,handler,tmp_path/'inbox',port=0);handler.publish=server.publish;server.start()
    def request(path,body=None,mime='application/json',key=None):
        raw=json.dumps(body).encode() if isinstance(body,dict) else body
        headers={'Authorization':'Bearer '+(key or token),'Content-Type':mime,'X-Request-ID':secrets.token_urlsafe(12)}
        try:
            with urlopen(Request(f'http://127.0.0.1:{server.port}'+path,data=raw,headers=headers),timeout=4) as response:
                content=response.read()
                return response.status,json.loads(content) if response.headers.get_content_type()=='application/json' else content
        except HTTPError as error:return error.code,json.loads(error.read())
    yield request,handler,server,calls,tmp_path
    server.stop()


def test_full_authenticated_screen_input_and_bidirectional_binary_transfer(computer_server):
    request,handler,server,calls,folder=computer_server
    assert request('/v1/desktop',key='wrong')[0]==401
    assert request('/v1/desktop')[1]['frame_id']=='screen'
    assert request('/v1/desktop/input',{'action':'keys','keys':['ENTER']})[0]==202
    deadline=time.monotonic()+2
    while not calls and time.monotonic()<deadline:threading.Event().wait(.01)
    assert calls==[{'action':'keys','keys':['ENTER']}]
    payload=b'\x00\x01\xff full file'
    assert request('/v1/files/upload?folder=&name=received.bin',payload,'application/octet-stream')[0]==202
    deadline=time.monotonic()+2
    while not (folder/'received.bin').exists() and time.monotonic()<deadline:threading.Event().wait(.01)
    assert (folder/'received.bin').read_bytes()==payload
    assert request('/v1/files/download?path=received.bin')==(200,payload)
    assert any(e['name']=='received.bin' for e in request('/v1/files')[1]['entries'])
    assert request('/v1/files/download?path=../outside')[0]==400
    handler.settings.remote_desktop_enabled=False
    assert request('/v1/desktop')[0]==400
    assert request('/v1/desktop/input',{'action':'keys','keys':['ENTER']})[0]==400
    assert request('/v1/files')[0]==400


def test_ai_instruction_requires_button_and_stop_invalidates_it(computer_server,monkeypatch):
    from yaa_lite.remote import desktop_agent
    request,handler,server,_,_=computer_server
    called=[]
    monkeypatch.setattr(desktop_agent,'run_desktop_task',lambda *args,**kwargs:called.append(True) or 'Done')
    handler.text('افتح واتساب ويب')
    token=server._events[-1]['token']
    assert not called
    handler.callback('approve:'+token);handler.callback('approve:'+token)
    assert called==[True]
    handler.text('/computer افتح المتصفح')
    token=server._events[-1]['token']
    assert request('/v1/desktop/stop',{})[0]==202
    handler.callback('approve:'+token)
    assert called==[True]


def test_ai_file_offer_returns_owner_download_without_reading_contents(tmp_path):
    private=b'private file contents must not appear in model messages'
    (tmp_path/'report.bin').write_bytes(private)
    files=RemoteFiles(tmp_path); offered=[]
    control=SimpleNamespace(cancel=threading.Event(),observe=lambda:{'window':'Assistant','elements':[]})
    class Runtime:
        n=0
        def native_turn(self,profile,messages,**kwargs):
            assert private.decode() not in str(messages)
            self.n+=1
            if self.n==1:return {'tool_calls':[{'name':'list_files','arguments':{'path':'','contains':'report'},'id':'list'}]}
            if self.n==2:
                assert 'report.bin' in messages[-1]['content']
                return {'tool_calls':[{'name':'send_file_to_phone','arguments':{'path':'report.bin'},'id':'offer'}]}
            assert 'not been saved' in messages[-1]['content']
            return {'content':'A download button is ready.'}
    result=run_desktop_task(Runtime(),control,'send report to my phone',lambda text:None,files=files,
                            offer_download=lambda path,name:offered.append((path,name)))
    assert offered==[('report.bin','report.bin')]
    assert 'ready' in result


def test_empty_file_upload_and_download_event(computer_server):
    request,handler,server,_,folder=computer_server
    assert request('/v1/files/upload?folder=&name=empty.txt',b'','application/octet-stream')[0]==202
    deadline=time.monotonic()+2
    while not (folder/'empty.txt').exists() and time.monotonic()<deadline:threading.Event().wait(.01)
    assert request('/v1/files/download?path=empty.txt')==(200,b'')
    event=server.publish('Ready',download_path='empty.txt',download_name='empty.txt')
    assert event['type']=='file' and event['download_path']=='empty.txt'


def test_keyboard_releases_modifiers_when_second_key_fails(desktop,monkeypatch):
    control,events=desktop
    def send(user,**data):
        events.append(data)
        if data=={'key':76}:raise DesktopError('input failed')
    monkeypatch.setattr(control,'_send',send)
    with pytest.raises(DesktopError):control.input({'action':'keys','keys':['CTRL','L']})
    assert events[-1]=={'key':17,'flags':2}


def test_cancelled_ai_does_not_even_observe_the_desktop():
    cancel=threading.Event();cancel.set()
    desktop=SimpleNamespace(cancel=cancel,observe=lambda:pytest.fail('Cancelled task captured the desktop'))
    assert 'أُوقفت' in run_desktop_task(None,desktop,'open browser',lambda text:None)


def test_desktop_permissions_require_explicit_boolean_opt_in(tmp_path,monkeypatch):
    from yaa_lite import config
    monkeypatch.setattr(config,'config_dir',lambda:tmp_path)
    (tmp_path/'settings.json').write_text(json.dumps({'remote_enabled':True,'remote_desktop_enabled':'false','remote_ai_enabled':True}))
    settings=Settings.load()
    assert settings.remote_enabled
    assert not settings.remote_desktop_enabled and not settings.remote_ai_enabled


def test_delayed_manual_keyboard_is_rejected_before_input(desktop):
    control,events=desktop
    control._frames['frame']=(1920,1080,time.monotonic()-60)
    with pytest.raises(DesktopError):control.input({'action':'text','text':'private typing','frame_id':'frame'})
    assert not events


def test_ui_automation_invokes_control_without_sending_mouse_click(desktop, monkeypatch):
    import sys
    from types import ModuleType
    control,events=desktop
    definitions=ModuleType('pywinauto.uia_defines')
    definitions.NoPatternInterfaceError=type('NoPatternInterfaceError',(Exception,),{})
    monkeypatch.setitem(sys.modules,'pywinauto',ModuleType('pywinauto'))
    monkeypatch.setitem(sys.modules,'pywinauto.uia_defines',definitions)
    called=[]
    item=SimpleNamespace(is_visible=lambda:True,is_enabled=lambda:True,
                         iface_invoke=SimpleNamespace(Invoke=lambda:called.append('invoke')))
    control._window=42;control._elements['id']=(item,time.monotonic())
    @contextmanager
    def session():yield SimpleNamespace(GetForegroundWindow=lambda:42,SetCursorPos=lambda *args:pytest.fail('mouse used'))
    monkeypatch.setattr(control,'_session',session)
    assert control.click_element('id')['ok']
    assert called==['invoke'] and events==[]


def test_ui_automation_failed_invoke_is_not_retried_with_mouse(desktop, monkeypatch):
    import sys
    from types import ModuleType
    control,events=desktop
    definitions=ModuleType('pywinauto.uia_defines')
    definitions.NoPatternInterfaceError=type('NoPatternInterfaceError',(Exception,),{})
    monkeypatch.setitem(sys.modules,'pywinauto',ModuleType('pywinauto'))
    monkeypatch.setitem(sys.modules,'pywinauto.uia_defines',definitions)
    def fail():raise RuntimeError('ambiguous result')
    item=SimpleNamespace(is_visible=lambda:True,is_enabled=lambda:True,iface_invoke=SimpleNamespace(Invoke=fail))
    control._window=42;control._elements['id']=(item,time.monotonic())
    @contextmanager
    def session():yield SimpleNamespace(GetForegroundWindow=lambda:42,SetCursorPos=lambda *args:pytest.fail('duplicate mouse click'))
    monkeypatch.setattr(control,'_session',session)
    with pytest.raises(DesktopError,match='افحص الواجهة'):
        control.click_element('id')
    assert events==[]


def test_ui_automation_without_invoke_uses_observed_element_position(desktop, monkeypatch):
    import sys
    from types import ModuleType
    control,events=desktop
    definitions=ModuleType('pywinauto.uia_defines')
    definitions.NoPatternInterfaceError=type('NoPatternInterfaceError',(Exception,),{})
    monkeypatch.setitem(sys.modules,'pywinauto',ModuleType('pywinauto'))
    monkeypatch.setitem(sys.modules,'pywinauto.uia_defines',definitions)
    class Item:
        def is_visible(self):return True
        def is_enabled(self):return True
        @property
        def iface_invoke(self):raise definitions.NoPatternInterfaceError()
        def rectangle(self):return SimpleNamespace(left=10,top=20,right=30,bottom=40)
    control._window=42;control._elements['id']=(Item(),time.monotonic())
    @contextmanager
    def session():yield SimpleNamespace(GetForegroundWindow=lambda:42,SetCursorPos=lambda x,y:events.append(('position',x,y)) or True)
    monkeypatch.setattr(control,'_session',session)
    assert control.click_element('id')['ok']
    assert events==[('position',20,30),{'flags':2},{'flags':4}]


def test_open_url_reuses_active_browser_and_current_tab(desktop, monkeypatch):
    control, events=desktop
    window=SimpleNamespace(handle=42)
    user=SimpleNamespace(GetForegroundWindow=lambda:42)
    @contextmanager
    def session():yield user
    monkeypatch.setattr(control,'_session',session)
    monkeypatch.setattr(control,'list_windows',lambda:{'windows':[{'id':'browser','process':'chrome.exe','active':True}]})
    monkeypatch.setattr(control,'_browser_window',lambda identifier, user:(window,55))
    monkeypatch.setattr(control,'_focus_window',lambda window,user:None)
    def record_input(data, *, expected_window):
        assert expected_window == window.handle
        events.append(data)
    monkeypatch.setattr(control,'input',record_input)
    result=control.open_url('https://example.test/Case')
    assert result['ok'] and 'تبويب المتصفح الحالي' in result['result']
    assert events==[{'action':'keys','keys':['CTRL','L']},{'action':'text','text':'https://example.test/Case'},{'action':'keys','keys':['ENTER']}]


def test_open_url_does_not_guess_between_browser_windows(desktop, monkeypatch):
    control,events=desktop
    monkeypatch.setattr(control,'list_windows',lambda:{'windows':[{'id':'a','process':'chrome.exe','active':False},{'id':'b','process':'msedge.exe','active':False}]})
    with pytest.raises(DesktopError,match='عدة نوافذ'):
        control.open_url('https://example.test')
    assert events==[]


def test_guarded_text_refuses_changed_foreground_window(desktop, monkeypatch):
    control, events = desktop

    @contextmanager
    def session():
        yield SimpleNamespace(GetForegroundWindow=lambda: 21)

    monkeypatch.setattr(control, '_session', session)
    control._frames['frame'] = (1920, 1080, time.monotonic(), 42)
    with pytest.raises(DesktopError, match='تغيّرت النافذة'):
        control.input({'action': 'text', 'text': 'مسودة', 'frame_id': 'frame', 'guard_window': True})
    assert not events


def test_unchanged_screen_omits_pixels_but_refreshes_input_frame(desktop, monkeypatch):
    from PIL import ImageGrab

    control, _ = desktop
    colour = ['white']
    monkeypatch.setattr(ImageGrab, 'grab', lambda **kw: Image.new('RGB', (1920, 1080), colour[0]))
    first = control.frame()
    unchanged = control.frame(known_image=first['image_id'])
    assert unchanged['unchanged'] is True
    assert 'image_b64' not in unchanged
    assert unchanged['frame_id'] != first['frame_id']
    assert control._frames[unchanged['frame_id']][3] == 42
    assert len(json.dumps(unchanged)) < len(json.dumps(first)) / 10

    colour[0] = 'black'
    changed = control.frame(known_image=first['image_id'])
    assert changed['image_id'] != first['image_id']
    assert changed['image_b64']


def test_partial_unicode_input_is_ambiguous_and_is_not_retried_by_agent(desktop, monkeypatch):
    control, events = desktop
    from yaa_lite.remote.desktop_agent import run_desktop_task

    def send(user, **data):
        events.append(data)
        if len(events) == 2:
            raise DesktopError('test failed after key down')

    monkeypatch.setattr(control, '_send', send)
    monkeypatch.setattr(control, 'observe', lambda: {'window': '', 'elements': []})
    calls = []
    def turn(*args, **kwargs):
        calls.append(True)
        return {'tool_calls': [{'name': 'type_text', 'arguments': {'text': 'اختبار'}}]}

    states = []
    result = run_desktop_task(SimpleNamespace(native_turn=turn), control, 'اكتب النص الآن',
                              lambda _: None, checkpoint=lambda *step: states.append(step))
    assert 'غير مؤكدة' in result
    assert len(calls) == 1 and len(events) == 2
    assert states == [(1, 'type_text', 'pending'), (1, 'type_text', 'unknown')]


def test_window_inventory_recheck_preserves_previously_observed_target(desktop, monkeypatch):
    control, events = desktop
    window = SimpleNamespace(
        handle=42, window_text=lambda: 'Editor', process_id=lambda: 99999,
        is_visible=lambda: True,
    )
    monkeypatch.setattr(control, '_enumerate_windows', lambda: [window])
    monkeypatch.setattr(control, '_process_image', lambda pid: 'editor.exe')
    previous = control.list_windows()['windows'][0]['id']
    assert len(control.list_windows(refresh_targets=False)['windows']) == 1
    assert control._window_entry(previous)[0] is window
    assert not events


@pytest.mark.parametrize('length', [0, 65537])
def test_upload_revocation_discards_staging_before_enqueue(computer_server, monkeypatch, length):
    request, handler, server, _, folder = computer_server
    checks = []
    original = handler.check_desktop

    def revoke():
        original()
        checks.append(True)
        if len(checks) > 1:
            raise RuntimeError('Sharing disabled')

    monkeypatch.setattr(handler, 'check_desktop', revoke)
    status, _ = request('/v1/files/upload?folder=&name=cancelled.bin',
                        b'x' * length, 'application/octet-stream')
    assert status == 400
    assert not list(server.inbox.glob('*.bin'))
    assert not (folder / 'cancelled.bin').exists()
    assert not server._requests
