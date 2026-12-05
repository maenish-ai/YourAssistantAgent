import json
from pathlib import Path
import secrets
import socket
import threading
from types import SimpleNamespace
import pytest
import requests
from yaa_lite.remote.home import identity,tls_context,pairing_payload,KEY_FILE,CERT_FILE
from yaa_lite.remote.mobile import MobileServer,MobileServerError
from yaa_lite.security.manager import SecurityManager


@pytest.fixture
def security(tmp_path):
    value=SecurityManager(tmp_path/'security');value.setup('',mode='none');return value


def test_private_identity_is_encrypted_persistent_and_qr_contains_only_public_identity(security):
    first,pem=identity(security);second,_=identity(security)
    assert first.serial_number==second.serial_number
    assert b'PRIVATE KEY' not in (security.root/KEY_FILE).read_bytes()
    assert pem not in (security.root/KEY_FILE).read_bytes()
    token=secrets.token_urlsafe(32)
    code=json.loads(pairing_payload(security,token,8443,'https://computer.example:8443','https://192.168.1.10:8443'))
    assert code['urls']==['https://192.168.1.10:8443','https://computer.example:8443']
    assert code['type']=='yaa-direct' and len(code['cert_sha256'])==64
    assert 'PRIVATE KEY' not in json.dumps(code)
    assert not list(security.root.glob('*.key'))


def test_public_plain_http_listener_is_never_allowed(tmp_path):
    with pytest.raises(MobileServerError,match='HTTPS'):
        MobileServer('A'*43,SimpleNamespace(),tmp_path,port=0,bind='0.0.0.0')


def test_application_factory_hosts_https_without_relay_configuration(security,tmp_path,monkeypatch):
    from yaa_lite.config import Settings
    from yaa_lite.remote import service
    from yaa_lite.remote.home import HomeWorker
    from yaa_lite.remote.settings import save_remote_token
    token=secrets.token_urlsafe(32);save_remote_token(security,token)
    handler=SimpleNamespace(capabilities=lambda:{'desktop':False},close=lambda:None,
                            recovery_queue_snapshot=lambda: {'text': 'snapshot'})
    monkeypatch.setattr(service,'RemoteAssistant',lambda *a,**k:handler)
    monkeypatch.setattr(service,'data_dir',lambda:tmp_path)
    settings=Settings(remote_enabled=True,remote_connection_mode='home',remote_home_port=0)
    worker=service.build_remote_worker(settings,security,None,None,None)
    assert isinstance(worker,HomeWorker) and worker.server.tls_context is not None
    worker.start();session=requests.Session();session.trust_env=False
    try:
        response=session.get('https://127.0.0.1:'+str(worker.server.port)+'/v1/capabilities',
            headers={'Authorization':'Bearer '+token},verify=str(security.root/CERT_FILE),timeout=3)
        assert response.status_code==200 and response.json()=={'desktop':False}
        queue_url = 'https://127.0.0.1:' + str(worker.server.port) + '/v1/desktop/task-queue'
        tls_options = {'verify': str(security.root / CERT_FILE), 'timeout': 3}
        assert session.get(queue_url, **tls_options).status_code == 401
        queue = session.get(queue_url, headers={'Authorization': 'Bearer ' + token}, **tls_options)
        assert queue.status_code == 200 and queue.json() == {'text': 'snapshot'}
    finally:session.close();worker.stop()


@pytest.mark.parametrize(('mode', 'relay_preview', 'expected'), [
    ('home', False, 'Saved cable'),
    ('direct', False, ''),
    ('relay', True, 'Saved cable'),
    ('relay', False, ''),
])
def test_saved_audio_output_respects_connection_mode(security, tmp_path, monkeypatch, mode, relay_preview, expected):
    from yaa_lite.config import Settings
    from yaa_lite.remote import mobile, service
    from yaa_lite.remote.settings import save_remote_token

    save_remote_token(security, secrets.token_urlsafe(32))
    handler = SimpleNamespace(close=lambda: None)
    monkeypatch.setattr(service, 'RemoteAssistant', lambda *args, **kwargs: handler)
    monkeypatch.setattr(service, 'data_dir', lambda: tmp_path)
    monkeypatch.setattr(mobile, 'sys', SimpleNamespace(platform='win32'))
    monkeypatch.setenv('YAA_LIVE_AUDIO_OUTPUT', 'Legacy cable')
    settings = Settings(remote_enabled=True, remote_connection_mode=mode, remote_home_port=0,
                        remote_live_audio_output='Saved cable', remote_relay_audio_preview=relay_preview)
    worker = service.build_remote_worker(settings, security, None, None, None)
    output = worker.audio_output if mode == 'relay' else getattr(worker, 'server', worker)._live_audio_output
    assert output == expected


def test_live_personal_https_auth_and_stalled_handshake_do_not_block_other_clients(security,tmp_path):
    received=[];context,_=tls_context(security);token=secrets.token_urlsafe(32)
    handler=SimpleNamespace(capabilities=lambda:{'desktop':False,'files':True},text=received.append,close=lambda:None)
    server=MobileServer(token,handler,tmp_path/'inbox',port=0,bind='0.0.0.0',tls_context=context)
    server.start();session=requests.Session();session.trust_env=False
    base='https://127.0.0.1:'+str(server.port)
    stalled=socket.create_connection(('127.0.0.1',server.port),timeout=2)
    try:
        kwargs={'verify':str(security.root/CERT_FILE),'timeout':3}
        assert session.get(base+'/v1/capabilities',**kwargs).status_code==401
        headers={'Authorization':'Bearer '+token}
        assert session.get(base+'/v1/capabilities',headers=headers,**kwargs).json()['files']
        assert session.get(base+'/v1/capabilities',headers={**headers,'Origin':'https://untrusted.example'},**kwargs).status_code==403
        headers['X-Request-ID']='self-host-request-123'
        assert session.post(base+'/v1/messages',headers=headers,json={'text':'hello directly'},**kwargs).status_code==202
        assert session.post(base+'/v1/messages',headers=headers,json={'text':'hello directly'},**kwargs).json()['duplicate']
        for _ in range(100):
            if received:break
            threading.Event().wait(.01)
        assert received==['hello directly']
        with pytest.raises(requests.exceptions.SSLError):
            session.get(base+'/v1/capabilities',headers=headers,timeout=3)
    finally:
        stalled.close();session.close();server.stop()


@pytest.fixture
def home_view(security,monkeypatch):
    import tkinter as tk
    from yaa_lite.config import Settings
    from yaa_lite.ui.app import App
    from yaa_lite.ui.settings_view import SettingsView
    monkeypatch.setattr(Settings,'save',lambda s:None)
    try:root=tk.Tk()
    except tk.TclError:pytest.skip('Tk display unavailable')
    root.geometry('1100x800');App._styles(root);calls=[]
    view=SettingsView(root,Settings(interface_language='en'),calls.append,security,remote_status=lambda:'Home test')
    view.pack(fill='both',expand=True);view.show_category('pairing');root.update()
    try:yield view,root,calls
    finally:view.destroy();root.destroy()


def test_desktop_audio_settings_list_check_and_save_selected_output(home_view, monkeypatch):
    import sys
    import time
    from yaa_lite.voice import audio_route_check
    from tkinter import ttk

    view, root, saved = home_view
    closed = []
    checked = []
    devices = [
        {'name': 'Virtual cable', 'max_output_channels': 2, 'max_input_channels': 0},
        {'name': 'Duplicate', 'max_output_channels': 2, 'max_input_channels': 0},
        {'name': 'Duplicate', 'max_output_channels': 2, 'max_input_channels': 0},
        {'name': 'Cable input', 'max_output_channels': 0, 'max_input_channels': 1},
    ]

    def stream(**options):
        assert options == {'device': 0, 'samplerate': 48000, 'channels': 2, 'dtype': 'int16'}
        return SimpleNamespace(close=lambda: closed.append(True))

    monkeypatch.setitem(sys.modules, 'sounddevice', SimpleNamespace(
        query_devices=lambda: devices,
        query_hostapis=lambda: [{'name': 'Windows WASAPI', 'devices': [0, 1, 2, 3]}],
        RawOutputStream=stream,
    ))
    monkeypatch.setattr(audio_route_check, 'verify_capture_route',
                        lambda audio, out, inp, *, samplerate: checked.append((out, inp, samplerate)))
    view.show_category('desktop')
    root.update()
    section = next(widget for widget in view.content.winfo_children() if widget.cget('text') == 'Phone microphone')
    controls = section.winfo_children()
    next(widget for widget in controls if isinstance(widget, ttk.Button) and widget.cget('text') == 'List audio devices').invoke()
    combo = next(widget for widget in controls if isinstance(widget, ttk.Combobox))
    assert tuple(combo['values']) == ('Virtual cable',)
    assert combo.get() == ''
    combo.current(0)
    next(widget for widget in controls if isinstance(widget, ttk.Button) and widget.cget('text') == 'Test output').invoke()
    assert closed == [True]
    inputs = [widget for widget in controls if isinstance(widget, ttk.Combobox)][1]
    assert tuple(inputs['values']) == ('Cable input',)
    inputs.current(0)
    verify = next(widget for widget in controls if isinstance(widget, ttk.Button) and widget.cget('text') == 'Verify cable audio')
    verify.invoke()
    deadline = time.monotonic() + 3
    while str(verify.cget('state')) == 'disabled' and time.monotonic() < deadline:
        root.update()
        time.sleep(0.02)
    assert str(verify.cget('state')) == 'normal'
    assert checked == [('Virtual cable', 'Cable input', 48000)]
    view.vars['remote_relay_audio_preview'].set(True)
    view.save()
    assert saved[-1].remote_live_audio_output == 'Virtual cable'
    assert saved[-1].remote_relay_audio_preview is True


def test_home_pairing_needs_no_relay_or_external_account_and_shows_real_qr(home_view):
    view,root,calls=home_view
    assert 'Home hosting is stopped' in view._remote_status_label.cget('text')
    view.vars['remote_home_lan_url'].set('https://192.168.1.10:8443')
    view.vars['remote_desktop_enabled'].set(True)
    view.save();root.update()
    assert calls[-1].remote_enabled and calls[-1].remote_connection_mode=='home'
    assert not calls[-1].remote_relay_url
    assert any(child.cget('image') for child in view._qr_panel.winfo_children())
    view._disable_phone();assert not calls[-1].remote_enabled


def test_qr_is_not_shown_when_real_app_reports_server_start_failure(home_view):
    view,root,calls=home_view
    view.remote_ready=lambda:False
    view.vars['remote_home_lan_url'].set('https://192.168.1.10:8443')
    view.save();root.update()
    assert not any(child.cget('image') for child in view._qr_panel.winfo_children())
    assert 'did not start' in view.status.cget('text')


def test_full_access_pairing_saves_real_desktop_ai_drive_and_awake_permissions(home_view):
    view,root,calls=home_view
    view.vars['remote_home_lan_url'].set('https://192.168.1.10:8443')
    assert not view.settings.remote_desktop_enabled
    view._full_access_pairing();root.update()
    saved=calls[-1]
    assert saved.remote_enabled and saved.remote_desktop_enabled and saved.remote_ai_enabled
    assert saved.remote_files_all_drives and saved.remote_keep_awake
    assert any(child.cget('image') for child in view._qr_panel.winfo_children())


def test_pairing_page_reopens_saved_relay_and_allows_switching_to_home(home_view):
    from dataclasses import replace

    view, root, _ = home_view
    view.settings = replace(view.settings, remote_connection_mode="relay",
                            remote_relay_url="https://relay.example.test", remote_enabled=False)
    view.show_category("pairing")
    root.update()
    assert view._pairing_page_mode == "relay"
    assert not view._show_pairing_qr()
    assert "Enable phone access" in view.status.cget("text")

    view._show_home_pairing()
    assert view._pairing_page_mode == "home"
    assert "remote_home_port" in view.vars
    view._show_relay_settings()
    assert view.vars["remote_relay_url"].get() == "https://relay.example.test"


def test_refresh_qr_uses_new_lan_address_without_restarting_host(home_view, monkeypatch):
    from yaa_lite.remote import home
    from yaa_lite.ui import pairing_qr

    view, _, calls = home_view
    addresses = iter(['192.168.1.10', '192.168.1.25'])
    monkeypatch.setattr(home, 'local_address', lambda: next(addresses))
    captured = []
    render_qr = pairing_qr.pairing_qr_image

    def record_payload(payload):
        captured.append(json.loads(payload))
        return render_qr(payload)

    monkeypatch.setattr(pairing_qr, 'pairing_qr_image', record_payload)
    view.save()
    view._show_pairing_qr_when_ready()
    assert len(calls) == 1
    assert [code['urls'] for code in captured] == [
        ['https://192.168.1.10:8443'], ['https://192.168.1.25:8443'],
    ]
    assert captured[0]['cert_sha256'] == captured[1]['cert_sha256']
    assert captured[0]['token'] == captured[1]['token']
    view.remote_ready = lambda: False
    view._show_pairing_qr_when_ready()
    assert not any(child.cget('image') for child in view._qr_panel.winfo_children())


def test_live_audio_preview_uses_authenticated_tls_and_explicit_playback(security, tmp_path, monkeypatch):
    from http.client import HTTPSConnection
    import ssl
    import sys

    token = secrets.token_urlsafe(32)
    context, _ = tls_context(security)
    enabled = True

    def check_desktop():
        if not enabled:
            raise PermissionError("Desktop access revoked")

    handler = SimpleNamespace(capabilities=lambda: {'desktop': True}, check_desktop=check_desktop)
    server = MobileServer(token, handler, tmp_path / 'inbox', port=0, tls_context=context)
    assert not server._live_audio_output
    server._live_audio_output = 'Virtual cable'
    written = []
    aborted = []
    route_checked = []
    revoke_on_write = False

    def write(block):
        nonlocal enabled
        written.append(block)
        if revoke_on_write:
            enabled = False

    def output_stream(**options):
        assert options == {'device': 0, 'samplerate': 48000, 'channels': 2, 'dtype': 'int16'}
        return OutputStream()

    class OutputStream:
        def __enter__(self):
            return SimpleNamespace(write=write, abort=lambda: aborted.append(True))

        def __exit__(self, *_):
            pass

        def close(self):
            route_checked.append(True)

    audio = SimpleNamespace(
        query_devices=lambda: [{'name': 'Virtual cable', 'max_output_channels': 2}],
        query_hostapis=lambda: [{'name': 'Windows WASAPI', 'devices': [0]}],
        RawOutputStream=output_stream,
    )
    monkeypatch.setitem(sys.modules, 'sounddevice', audio)
    server.start()
    base = f'https://127.0.0.1:{server.port}'
    options = {'verify': str(security.root / CERT_FILE), 'timeout': 3}
    headers = {'Authorization': f'Bearer {token}', 'Content-Type': 'application/octet-stream'}
    path = f'{base}/v1/desktop/live-audio'
    try:
        assert requests.get(f'{base}/v1/capabilities', headers=headers, **options).json()['live_audio_preview']
        assert requests.get(path, **options).status_code == 401
        assert route_checked == []
        enabled = False
        assert requests.get(path, headers=headers, **options).status_code == 403
        enabled = True
        endpoint = server._live_audio_output
        server._live_audio_output = 'Unavailable cable'
        assert requests.get(path, headers=headers, **options).status_code == 503
        server._live_audio_output = endpoint
        assert requests.get(path, headers=headers, **options).json() == {'ready': True}
        assert route_checked == [True]
        assert written == []
        assert requests.post(path, data=b'\x01\x02', **options).status_code == 401
        assert requests.post(path, data=b'\x01', headers=headers, **options).status_code == 400
        # An oversized declaration is rejected before the server reads the body.
        # A full write racing the TLS close can surface EOF on Windows instead
        # of allowing the client to read the rejection response.
        connection = HTTPSConnection('127.0.0.1', server.port, timeout=3,
                                     context=ssl.create_default_context(cafile=options['verify']))
        try:
            connection.request('POST', '/v1/desktop/live-audio',
                               headers={**headers, 'Content-Length': '960002'})
            assert connection.getresponse().status == 413
        finally:
            connection.close()
        response = requests.post(path, data=b'\x01\x02\x03\x04', headers=headers, **options)
        assert response.status_code == 200
        assert response.json()['received_bytes'] == 4
        assert b''.join(written) == b'\x01\x02\x01\x02\x03\x04\x03\x04'
        revoke_on_write = True
        response = requests.post(path, data=b'\x01\x02', headers=headers, **options)
        assert response.status_code == 409
        assert response.json()['error'] == 'live_audio_interrupted'
        assert aborted == [True]
        assert not list(server.inbox.iterdir())
    finally:
        server.stop()
