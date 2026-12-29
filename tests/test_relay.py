import base64
from contextlib import closing, contextmanager
import hashlib
import io
import json
from pathlib import Path
import secrets
import sqlite3
import threading
import time
from types import SimpleNamespace
import zipfile

import pytest
import requests

from relay_server.server import Broker,RelayServer
from relay_server.setup import configure
from yaa_lite.remote.relay_protocol import RelayKeys,origin,b64
from yaa_lite.remote.relay_bridge import RelayBridge,CHUNK,_retry_delay
from yaa_lite.remote.mobile import MobileServer
from yaa_lite.remote.files import RemoteFiles
from yaa_lite.remote.settings import pairing_payload,save_relay_enrollment,load_relay_enrollment
from yaa_lite.security.manager import SecurityManager


def test_relay_base64url_decoder_rejects_noncanonical_or_malformed_values():
    from yaa_lite.remote.relay_protocol import unb64

    assert unb64("") == b""
    assert unb64(b64(b"relay payload")) == b"relay payload"
    for malformed in (None, 7, "A", "A=", "AA+/", "A" * 21 + "B"):
        with pytest.raises(ValueError):
            unb64(malformed)


def test_relay_envelope_rejects_noncanonical_fields_and_boolean_versions():
    keys = RelayKeys("D" * 43)
    valid = keys.seal("request", "request-0000001", {"op": "status", "args": {}})
    assert keys.open("request", valid)["op"] == "status"
    invalid_envelopes = [
        {**valid, "v": True},
        {**valid, "nonce": valid["nonce"] + "="},
        {**valid, "nonce": "!" * 16},
        {**valid, "ciphertext": valid["ciphertext"] + "="},
        {**valid, "ciphertext": valid["ciphertext"][:-1] + "B"},
        {**valid, "id": []},
        {**valid, "ciphertext": None},
    ]
    for envelope in invalid_envelopes:
        with pytest.raises(ValueError):
            keys.open("request", envelope)


def test_relay_broker_rejects_noncanonical_envelopes():
    valid = {
        "v": 1,
        "id": "request_1234",
        "nonce": "A" * 16,
        "ciphertext": "A" * 22,
    }
    assert Broker.envelope(valid)
    invalid = [
        {**valid, "v": True},
        {**valid, "nonce": "A" * 15 + "="},
        {**valid, "nonce": "!" * 16},
        {**valid, "ciphertext": "A" * 21 + "B"},
        {**valid, "ciphertext": "A" * 21 + "="},
        {**valid, "id": []},
    ]
    assert all(not Broker.envelope(value) for value in invalid)



def test_relay_base64url_round_trips_across_all_padding_boundaries():
    from yaa_lite.remote.relay_protocol import unb64

    for size in range(257):
        raw = bytes((index * 37 + size) % 256 for index in range(size))
        assert unb64(b64(raw)) == raw


def test_relay_http_rejects_noncanonical_envelope_without_queueing(relay):
    keys = relay.bridge.keys
    identifier = secrets.token_urlsafe(16)
    envelope = keys.seal("request", identifier, {
        "time": time.time(),
        "op": "http",
        "args": http_args("POST", "/v1/messages", {"text": "must not be queued"}),
    })
    envelope["v"] = True
    response = relay.client.post(
        relay.bridge.channel_url + "/requests",
        headers={"Authorization": "Bearer " + keys.phone_auth},
        json=envelope,
        timeout=4,
    )
    assert response.status_code == 400
    info = relay.broker.channels[keys.channel]
    assert identifier not in info["jobs"]
    assert identifier not in info["queue"]
    assert relay.handler.messages == []


def test_python_android_crypto_vector_and_direction_binding():
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    keys=RelayKeys('A'*43)
    assert keys.channel=='ec5631b9363f44ff891f50059b369184'
    assert keys.phone_auth=='01gtYqevY0uUgT4MmagzkjM0CoK1sbtbai4NFb1UoCQ'
    assert b64(AESGCM(keys.key).encrypt(bytes(12),b'hello',keys.aad('request','test-request-0001')))=='xcmoYpEA9_xu_a66Kxcx3Aq2p0VI'
    sealed=keys.seal('request','request-00001',{'time':time.time(),'op':'http','args':{}})
    assert keys.open('request',sealed)['op']=='http'
    with pytest.raises(Exception):keys.open('response',sealed)
    damaged=dict(sealed,id='request-00002')
    with pytest.raises(Exception):keys.open('request',damaged)
    damaged=dict(sealed,ciphertext='A'+sealed['ciphertext'][1:])
    if damaged==sealed:damaged['ciphertext']='B'+sealed['ciphertext'][1:]
    with pytest.raises(Exception):keys.open('request',damaged)


@pytest.mark.parametrize('url',['http://public.example','https://name:password@server.example','https://server.example/path','https://server.example?secret=key','https://server.example#fragment'])
def test_no_insecure_or_credentialed_relay_origins(url):
    with pytest.raises(ValueError):origin(url)


def test_reconnect_delay_increases_and_is_capped():
    assert [_retry_delay(i, jitter=1) for i in range(1, 8)] == [1, 2, 4, 8, 16, 30, 30]
    assert .8 <= _retry_delay(1) <= 1.2
    assert _retry_delay(1000000, jitter=1.2) == 30


def test_enrollment_file_is_encrypted_and_not_in_pairing_qr(tmp_path):
    security=SecurityManager(tmp_path/'security');security.setup('',mode='none')
    enrollment=secrets.token_urlsafe(48);token=secrets.token_urlsafe(32)
    save_relay_enrollment(security,enrollment)
    assert load_relay_enrollment(security)==enrollment
    assert enrollment.encode() not in (security.root/'relay-enrollment.enc').read_bytes()
    payload=pairing_payload('https://relay.example',token)
    assert enrollment not in payload
    assert json.loads(payload)=={'type':'yaa-relay','v':1,'url':'https://relay.example','token':token}
    import qrcode
    image=qrcode.make(payload);buffer=io.BytesIO();image.save(buffer,format='PNG')
    assert buffer.getvalue().startswith(b'\x89PNG')


def test_host_setup_does_not_overwrite_credentials(tmp_path):
    path=configure(tmp_path,'relay.example.com')
    config=json.loads(path.read_text());assert config['relay_url']=='https://relay.example.com'
    assert len(config['enrollment_key'])>=32
    with pytest.raises(ValueError):configure(tmp_path,'other.example.com')
    assert json.loads(path.read_text())==config
    with pytest.raises(ValueError):configure(tmp_path,'https://not-a-domain/path')


class Handler:
    def __init__(self,folder):
        self.files=RemoteFiles(folder);self.messages=[];self.documents=[];self.callbacks=[];self.enabled=True
        self.desktop=SimpleNamespace(frame=lambda:{'image_b64':'fake-private-screen','frame_id':'frame','width':10,'height':10})
    def check_desktop(self):
        if not self.enabled:raise ValueError('disabled')
    def text(self,value):self.messages.append(value)
    def document(self,path,caption):self.documents.append(Path(path).read_bytes());Path(path).unlink()
    def callback(self,value):self.callbacks.append(value)
    def file_import(self,path,folder,name):
        try:self.files.import_file(path,folder,name)
        finally:Path(path).unlink(missing_ok=True)
    def capabilities(self):return {'desktop':True,'files':True}
    def close(self):self.enabled=False


@pytest.fixture
def relay(tmp_path):
    shared=tmp_path/'shared';shared.mkdir()
    handler=Handler(shared);mobile=MobileServer(secrets.token_urlsafe(32),handler,tmp_path/'inbox',port=0)
    mobile.start();key=secrets.token_urlsafe(48);broker=Broker(key);server=RelayServer(('127.0.0.1',0),broker)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    address='http://127.0.0.1:'+str(server.server_address[1])
    bridge=RelayBridge(address,key,mobile._token,mobile,tmp_path/'bridge',local_test=True);bridge.remote.trust_env=False;bridge.start()
    client=requests.Session();client.trust_env=False
    deadline=time.monotonic()+3
    while not bridge.connected and time.monotonic()<deadline:threading.Event().wait(.01)
    assert bridge.connected
    def rpc(op,args,*,identifier=None,envelope=None):
        identifier=identifier or secrets.token_urlsafe(16)
        envelope=envelope or bridge.keys.seal('request',identifier,{'time':time.time(),'op':op,'args':args})
        headers={'Authorization':'Bearer '+bridge.keys.phone_auth}
        sent=client.post(bridge.channel_url+'/requests',headers=headers,json=envelope,timeout=4);assert sent.status_code==202,sent.text
        result=client.get(bridge.channel_url+'/requests/'+identifier,headers=headers,timeout=23)
        assert result.status_code==200,result.text
        opened=bridge.keys.open('response',result.json())
        return opened,envelope
    yield SimpleNamespace(rpc=rpc,bridge=bridge,broker=broker,server=server,client=client,handler=handler,folder=shared,address=address)
    bridge.stop();mobile.stop();server.shutdown();server.server_close();bridge.thread.join(timeout=2);client.close()


def http_args(method,path,body=None):
    return {'method':method,'path':path,'body':b64(json.dumps(body).encode()) if body is not None else ''}


def wait_for(predicate):
    deadline=time.monotonic()+3
    while not predicate() and time.monotonic()<deadline:threading.Event().wait(.01)
    assert predicate()


def test_encrypted_http_requests_and_no_plaintext_at_broker(relay):
    message='owner-private-message-with-sensitive-details'
    response,envelope=relay.rpc('http',http_args('POST','/v1/messages',{'text':message}))
    assert response['ok'] and response['status']==202
    wait_for(lambda:len(relay.handler.messages)==1)
    assert relay.handler.messages==[message]
    assert message not in repr(relay.broker.channels)
    assert message not in json.dumps(envelope)
    assert relay.bridge.token not in repr(relay.broker.channels)
    result,_=relay.rpc('http',http_args('GET','/v1/desktop'))
    assert 'fake-private-screen' in base64.urlsafe_b64decode(result['body']+'='*(-len(result['body'])%4)).decode()
    assert 'fake-private-screen' not in repr(relay.broker.channels)


def test_replayed_rpc_has_no_duplicate_effect_even_after_connector_restart(relay):
    identifier=secrets.token_urlsafe(16)
    args=http_args('POST','/v1/messages',{'text':'run once'})
    first,envelope=relay.rpc('http',args,identifier=identifier)
    wait_for(lambda:len(relay.handler.messages)==1)
    assert relay.bridge.handle(envelope)==relay.bridge.cache[identifier]
    relay.bridge.cache.clear()
    result=relay.bridge.keys.open('response',relay.bridge.handle(envelope))
    assert not result['ok'] and 'already_processed' in result['error']
    assert relay.handler.messages==['run once']
    assert first['status']==202


def test_retransmitting_same_envelope_after_lost_response_runs_once(relay):
    identifier=secrets.token_urlsafe(16)
    envelope=relay.bridge.keys.seal('request',identifier,{
        'time':time.time(),'op':'http','args':http_args('POST','/v1/messages',{'text':'one operation'})})
    headers={'Authorization':'Bearer '+relay.bridge.keys.phone_auth}
    for _ in range(2):
        response=relay.client.post(relay.bridge.channel_url+'/requests',headers=headers,json=envelope,timeout=4)
        assert response.status_code==202
    reply=relay.client.get(relay.bridge.channel_url+'/requests/'+identifier,headers=headers,timeout=23)
    assert reply.status_code==200
    assert relay.bridge.keys.open('response',reply.json())['status']==202
    wait_for(lambda:len(relay.handler.messages)==1)
    # A further retransmission of the exact envelope retrieves the same result;
    # it does not enqueue another text command.
    assert relay.client.post(relay.bridge.channel_url+'/requests',headers=headers,json=envelope,timeout=4).status_code==202
    assert relay.client.get(relay.bridge.channel_url+'/requests/'+identifier,headers=headers,timeout=23).status_code==200
    assert relay.handler.messages==['one operation']


def test_expired_envelope_and_role_separation(relay):
    keys=relay.bridge.keys;identifier=secrets.token_urlsafe(12)
    expired=keys.seal('request',identifier,{'time':time.time()-1000,'op':'http','args':http_args('POST','/v1/messages',{'text':'no'})})
    result=keys.open('response',relay.bridge.handle(expired));assert 'expired' in result['error']
    assert not relay.handler.messages
    denied=relay.client.post(relay.bridge.channel_url+'/requests',headers={'Authorization':'Bearer '+keys.desktop_auth},json=expired)
    assert denied.status_code==403
    denied=relay.client.get(relay.bridge.channel_url+'/next',headers={'Authorization':'Bearer '+keys.phone_auth})
    assert denied.status_code==403
    denied=relay.client.post(relay.address+'/relay/v1/register',headers={'Authorization':'Bearer '+'x'*43},json={})
    assert denied.status_code==403


def test_chunked_binary_upload_download_and_integrity(relay):
    content=secrets.token_bytes(CHUNK*2+37)
    start,_=relay.rpc('upload_start',{'path':'/v1/files/upload?folder=&name=sample.bin','mime':'application/octet-stream','size':len(content)})
    transfer=start['transfer']
    for offset in range(0,len(content),CHUNK):
        chunk=content[offset:offset+CHUNK]
        result,_=relay.rpc('upload_chunk',{'transfer':transfer,'offset':offset,'data':b64(chunk)})
        assert result['offset']==offset+len(chunk)
    assert not (relay.folder/'sample.bin').exists()
    finish,_=relay.rpc('upload_finish',{'transfer':transfer,'sha256':hashlib.sha256(content).hexdigest()})
    assert finish['status']==202
    wait_for(lambda:(relay.folder/'sample.bin').exists())
    assert (relay.folder/'sample.bin').read_bytes()==content
    download,_=relay.rpc('download_start',{'path':'sample.bin'});received=bytearray()
    while True:
        result,_=relay.rpc('download_chunk',{'transfer':download['transfer'],'offset':len(received)})
        data=base64.urlsafe_b64decode(result['data']+'='*(-len(result['data'])%4));received.extend(data)
        if result['done']:
            assert result['sha256']==hashlib.sha256(received).hexdigest();break
    assert bytes(received)==content
    assert not relay.bridge.transfers
    assert 'sample.bin' not in repr(relay.broker.channels)


def test_bad_transfer_path_size_offset_and_hash_never_write_shared_file(relay):
    result,_=relay.rpc('upload_start',{'path':'https://evil.example','mime':'application/octet-stream','size':10})
    assert not result['ok']
    result,_=relay.rpc('upload_start',{'path':'/v1/uploads','mime':'application/zip','size':21*1024*1024})
    assert not result['ok']
    start,_=relay.rpc('upload_start',{'path':'/v1/files/upload?folder=&name=no.bin','mime':'application/octet-stream','size':3})
    transfer=start['transfer']
    result,_=relay.rpc('upload_chunk',{'transfer':transfer,'offset':1,'data':b64(b'abc')});assert not result['ok']
    relay.rpc('upload_chunk',{'transfer':transfer,'offset':0,'data':b64(b'abc')})
    result,_=relay.rpc('upload_finish',{'transfer':transfer,'sha256':'0'*64})
    assert not result['ok'] and not (relay.folder/'no.bin').exists()
    assert not relay.bridge.transfers
    assert not list(relay.bridge.root.glob('relay-upload-*'))
    result,_=relay.rpc('download_start',{'path':'../outside'});assert not result['ok']


def test_relay_restart_reconnects_same_pairing_without_new_code(relay):
    address=relay.server.server_address
    relay.server.shutdown();relay.server.server_close()
    replacement=RelayServer(address,Broker(relay.bridge.enrollment))
    thread=threading.Thread(target=replacement.serve_forever,daemon=True);thread.start()
    try:
        deadline=time.monotonic()+10
        while relay.bridge.keys.channel not in replacement.broker.channels and time.monotonic()<deadline:
            threading.Event().wait(.03)
        assert relay.bridge.keys.channel in replacement.broker.channels
        result,_=relay.rpc('http',http_args('GET','/v1/capabilities'))
        assert result['ok'] and result['status']==200
    finally:replacement.shutdown();replacement.server_close()


def test_broker_caps_queue_and_rejects_conflicting_reused_ids():
    keys=RelayKeys(secrets.token_urlsafe(32));key=secrets.token_urlsafe(48);broker=Broker(key)
    assert broker.register(key,{'channel':keys.channel,'phone_auth':keys.phone_auth,'desktop_auth':keys.desktop_auth})[0]==200
    info=broker.channels[keys.channel]
    for index in range(32):
        envelope=keys.seal('request','request-id-'+str(index),{'time':time.time(),'op':'http','args':{}})
        assert broker.request(info,envelope)[0]==202
    assert broker.request(info,keys.seal('request','request-id-33',{}))[0]==429
    assert broker.request(info,keys.seal('request','request-id-0',{'changed':True}))[0]==409


def test_zero_byte_file_and_disabled_transfers(relay):
    start,_=relay.rpc('upload_start',{'path':'/v1/files/upload?folder=&name=empty.txt','mime':'application/octet-stream','size':0})
    finish,_=relay.rpc('upload_finish',{'transfer':start['transfer'],'sha256':hashlib.sha256(b'').hexdigest()})
    assert finish['status']==202
    wait_for(lambda:(relay.folder/'empty.txt').exists())
    assert (relay.folder/'empty.txt').read_bytes()==b''
    start,_=relay.rpc('download_start',{'path':'empty.txt'})
    result,_=relay.rpc('download_chunk',{'transfer':start['transfer'],'offset':0})
    assert result['done'] and result['data']=='' and result['sha256']==hashlib.sha256(b'').hexdigest()
    relay.handler.enabled=False
    result,_=relay.rpc('upload_start',{'path':'/v1/files/upload?folder=&name=no.txt','mime':'application/octet-stream','size':3})
    assert not result['ok'] and not relay.bridge.transfers


def test_transient_relay_files_are_not_backed_up(tmp_path,monkeypatch):
    from yaa_lite.backup import crypto_backup
    data=tmp_path/'data';config=tmp_path/'config';config.mkdir();data.mkdir()
    (data/'mobile/inbox').mkdir(parents=True);(data/'mobile/relay').mkdir()
    (data/'mobile/inbox/upload.bin').write_bytes(b'private staging')
    (data/'mobile/relay/relay-upload-file').write_bytes(b'private staging')
    (data/'mobile/conversation.json').write_text('{}')
    monkeypatch.setattr(crypto_backup,'data_dir',lambda:data)
    monkeypatch.setattr(crypto_backup,'config_dir',lambda:config)
    with zipfile.ZipFile(io.BytesIO(crypto_backup._zip_payload())) as archive:
        assert 'data/mobile/conversation.json' in archive.namelist()
        assert not any('/inbox/' in name or '/relay/' in name for name in archive.namelist())


def test_deployment_secret_file_cannot_be_published_in_zip():
    from yaa_lite.github_upload_v430 import _validate_name,GitHubUploadError
    with pytest.raises(GitHubUploadError,match='credential'):_validate_name('relay_server/desktop-setup.json')


def test_invalid_saved_connection_mode_falls_back_safely(tmp_path,monkeypatch):
    from yaa_lite import config
    monkeypatch.setattr(config,'config_dir',lambda:tmp_path)
    (tmp_path/'settings.json').write_text(json.dumps({'remote_connection_mode':[]}))
    assert config.Settings.load().remote_connection_mode=='direct'


def test_encrypted_desktop_text_status_survives_new_transport_ids(relay):
    from yaa_lite.remote.relay_protocol import unb64

    writes = []
    relay.handler.desktop_text = lambda body: writes.append(body['text']) or {'state': 'verified'}
    path = '/v1/desktop/text'
    body = dict(text='نص عربي', operation_id='draft_reconnect_01', frame_id='known', chatgpt=True)
    first, _ = relay.rpc('http', http_args('POST', path, body))
    retry, _ = relay.rpc('http', http_args('POST', path, body))
    assert first['status'] == retry['status'] == 202
    assert json.loads(unb64(retry['body']))['duplicate']
    state, _ = relay.rpc('http', http_args('GET', path + '?id=draft_reconnect_01'))
    assert json.loads(unb64(state['body'])) == {'state': 'verified'}
    assert writes == ['نص عربي']


def test_encrypted_audio_preview_plays_once_after_complete_upload(relay, monkeypatch):
    from contextlib import contextmanager
    import sys

    captured = []
    checked = []

    class OutputStream:
        def __enter__(self):
            return SimpleNamespace(write=captured.append, abort=lambda: None)

        def __exit__(self, *_):
            pass

        def close(self):
            checked.append(True)

    def output_stream(**settings):
        assert settings == {'device': 0, 'samplerate': 48000, 'channels': 1, 'dtype': 'int16'}
        return OutputStream()

    fake = SimpleNamespace(
        query_devices=lambda: [{'name': 'explicit output', 'max_output_channels': 1}],
        query_hostapis=lambda: [{'name': 'Windows WASAPI', 'devices': [0]}],
        RawOutputStream=output_stream,
    )
    monkeypatch.setitem(sys.modules, 'sounddevice', fake)
    assert not relay.rpc('audio_begin', {'length': 4})[0]['ok']
    relay.bridge._audio_output = 'explicit output'
    capability, _ = relay.rpc('http', http_args('GET', '/v1/capabilities'))
    from yaa_lite.remote.relay_protocol import unb64
    capabilities = json.loads(unb64(capability['body']))
    assert capabilities['live_audio_preview'] is True
    assert capabilities['relay_audio_probe'] is True
    relay.handler.enabled = False
    assert relay.rpc('audio_probe', {})[0]['error'] == 'relay_audio_desktop_disabled'
    relay.handler.enabled = True
    relay.bridge._audio_output = 'unavailable output'
    assert relay.rpc('audio_probe', {})[0]['error'] == 'relay_audio_output_unavailable'
    relay.bridge._audio_output = 'explicit output'
    assert relay.rpc('audio_probe', {})[0]['ready'] is True
    assert checked == [True] and not captured
    assert relay.bridge._audio_stream is None
    start, _ = relay.rpc('audio_begin', {'length': 4})
    stream = {'stream': start['stream']}
    assert not relay.rpc('audio_finish', stream)[0]['ok']
    assert not relay.rpc('audio_append', {**stream, 'offset': 2, 'body': b64(b'ab')})[0]['ok']
    packet = {**stream, 'offset': 0, 'body': b64(b'abcd')}
    assert relay.rpc('audio_append', packet)[0]['ok']
    assert relay.rpc('audio_append', packet)[0]['ok']
    assert not captured
    assert relay.rpc('audio_finish', stream)[0]['ok']
    wait_for(lambda: bool(captured))
    assert relay.rpc('audio_finish', stream)[0]['ok']
    wait_for(lambda: relay.rpc('audio_status', stream)[0]['state'] == 'done')
    assert captured == [b'abcd']
    newer, _ = relay.rpc('audio_begin', {'length': 4})
    assert relay.rpc('audio_stop', {'stream': newer['stream']})[0]['state'] == 'stopped'
    assert not relay.rpc('audio_append', {**packet, 'stream': newer['stream']})[0]['ok']


def test_relay_audio_revocation_aborts_before_the_next_write(relay, monkeypatch):
    import sys

    writes = []
    aborted = []

    def write(block):
        writes.append(block)
        relay.handler.enabled = False

    @contextmanager
    def output_stream(**settings):
        yield SimpleNamespace(write=write, abort=lambda: aborted.append(True))

    monkeypatch.setitem(sys.modules, 'sounddevice', SimpleNamespace(
        query_devices=lambda: [{'name': 'explicit output', 'max_output_channels': 1}],
        query_hostapis=lambda: [{'name': 'Windows WASAPI', 'devices': [0]}],
        RawOutputStream=output_stream,
    ))
    relay.bridge._audio_output = 'explicit output'
    clip = bytes(3840)
    start, _ = relay.rpc('audio_begin', {'length': len(clip)})
    target = {'stream': start['stream']}
    assert relay.rpc('audio_append', {**target, 'offset': 0, 'body': b64(clip)})[0]['ok']
    assert relay.rpc('audio_finish', target)[0]['ok']
    wait_for(lambda: relay.rpc('audio_status', target)[0]['state'] == 'stopped')
    assert writes == [bytes(1920)]
    assert aborted == [True]


def test_relay_replay_database_is_encrypted_and_pairing_scoped(tmp_path):
    from yaa_lite.storage.encrypted_sqlite import DATABASE_MAGIC

    token = secrets.token_urlsafe(32)
    enrollment = secrets.token_urlsafe(48)
    root = tmp_path / 'bridge'
    server = SimpleNamespace(port=1)
    first = RelayBridge('http://127.0.0.1:12345', enrollment, token, server, root, local_test=True)
    assert first.database.read_bytes().startswith(DATABASE_MAGIC)
    identifier = secrets.token_urlsafe(16)
    request = first.keys.seal('request', identifier, {'time': time.time(), 'op': 'http', 'args': http_args('GET', '/v1/capabilities')})
    first.handle(request)
    first.stop()
    second = RelayBridge('http://127.0.0.1:12345', enrollment, token, server, root, local_test=True)
    result = second.keys.open('response', second.handle(request))
    assert 'already_processed' in result['error']
    assert second.database.read_bytes().startswith(DATABASE_MAGIC)
    other = RelayBridge('http://127.0.0.1:12345', enrollment, secrets.token_urlsafe(32), server, root, local_test=True)
    assert other.database != second.database
    assert other.database.read_bytes().startswith(DATABASE_MAGIC)
    second.stop()
    other.stop()


def test_legacy_plaintext_relay_replay_database_is_migrated_and_removed(tmp_path):
    from yaa_lite.storage.encrypted_sqlite import DATABASE_MAGIC

    token = secrets.token_urlsafe(32)
    enrollment = secrets.token_urlsafe(48)
    root = tmp_path / 'bridge'
    root.mkdir()
    legacy = root / 'relay-replay.sqlite3'
    keys = RelayKeys(token)
    identifier = secrets.token_urlsafe(16)
    with closing(sqlite3.connect(legacy)) as db, db:
        db.execute('CREATE TABLE seen(channel TEXT,id TEXT,created REAL,PRIMARY KEY(channel,id))')
        db.execute('INSERT INTO seen VALUES(?,?,?)', (keys.channel, identifier, time.time()))
    bridge = RelayBridge('http://127.0.0.1:12345', enrollment, token, SimpleNamespace(port=1), root, local_test=True)
    assert not legacy.exists()
    assert bridge.database.read_bytes().startswith(DATABASE_MAGIC)
    request = keys.seal('request', identifier, {'time': time.time(), 'op': 'http', 'args': http_args('GET', '/v1/capabilities')})
    result = keys.open('response', bridge.handle(request))
    assert 'already_processed' in result['error']
    bridge.stop()


def test_relay_can_read_recovery_queue_while_chat_worker_is_blocked(relay, monkeypatch):
    entered = threading.Event()
    release = threading.Event()
    finished = threading.Event()

    def busy_chat(_):
        entered.set()
        release.wait(10)
        finished.set()

    monkeypatch.setattr(relay.handler, 'text', busy_chat)
    relay.handler.recovery_queue_snapshot = lambda: {'text': 'مهام تحتاج مراجعة'}
    relay.handler.recovery_task_snapshot = lambda ident, *, before: {'id': '42', 'steps': [], 'before': before} if ident == 42 else None
    try:
        submitted, _ = relay.rpc('http', http_args('POST', '/v1/messages', {'text': 'wait'}))
        assert submitted['status'] == 202
        assert entered.wait(3)
        result, _ = relay.rpc('http', http_args('GET', '/v1/desktop/task-queue'))
        from yaa_lite.remote.relay_protocol import unb64
        assert result['status'] == 200
        assert json.loads(unb64(result['body'])) == {'text': 'مهام تحتاج مراجعة'}
        invalid, _ = relay.rpc('http', http_args('GET', '/v1/desktop/task-queue?session=123'))
        assert invalid['status'] == 400
        task, _ = relay.rpc('http', http_args('GET', '/v1/desktop/task?id=42'))
        assert task['status'] == 200
        assert json.loads(unb64(task['body'])) == {'id': '42', 'steps': [], 'before': None}
        older, _ = relay.rpc('http', http_args('GET', '/v1/desktop/task?id=42&before=5'))
        assert older['status'] == 200 and json.loads(unb64(older['body']))['before'] == 5
        missing, _ = relay.rpc('http', http_args('GET', '/v1/desktop/task?id=43'))
        assert missing['status'] == 404
        invalid_task, _ = relay.rpc('http', http_args('GET', '/v1/desktop/task?id=42&session=1'))
        assert invalid_task['status'] == 400
        assert not finished.is_set()
    finally:
        release.set()


def test_relay_draft_review_returns_only_new_frame(relay):
    from yaa_lite.remote.relay_protocol import unb64

    calls = []
    relay.handler.check_desktop = lambda: calls.append('access')
    relay.handler.prepare_chatgpt_draft = lambda: {'frame_id': 'fresh', 'draft_ready': True}
    response, _ = relay.rpc('http', http_args('GET', '/v1/desktop?draft=chatgpt'))
    assert response['status'] == 200
    assert json.loads(unb64(response['body'])) == {'frame_id': 'fresh', 'draft_ready': True}
    assert calls == ['access']


@pytest.mark.parametrize('operation', ['upload_chunk', 'upload_finish', 'download_chunk'])
def test_revoked_file_transfer_discards_relay_state(relay, operation):
    path = relay.folder / 'revoked.bin'
    if operation == 'download_chunk':
        path.write_bytes(b'abc')
        start, _ = relay.rpc('download_start', {'path': path.name})
        args = {'offset': 0}
    else:
        start, _ = relay.rpc('upload_start', {
            'path': '/v1/files/upload?folder=&name=revoked.bin',
            'mime': 'application/octet-stream', 'size': 3})
        args = {'offset': 0, 'data': b64(b'abc')}
        if operation == 'upload_finish':
            relay.rpc('upload_chunk', dict(args, transfer=start['transfer']))
            args = {'sha256': hashlib.sha256(b'abc').hexdigest()}
    args['transfer'] = start['transfer']
    relay.handler.enabled = False
    denied, _ = relay.rpc(operation, args)
    assert not denied['ok']
    assert not relay.bridge.transfers
    assert not list(relay.bridge.root.glob('relay-upload-*'))
    relay.handler.enabled = True
    retry, _ = relay.rpc(operation, args)
    assert not retry['ok']
    if operation != 'download_chunk':
        assert not path.exists()


@pytest.mark.parametrize('change', ['append', 'rewrite', 'truncate'])
def test_relay_download_rejects_change_between_blocks(relay, change):
    path = relay.folder / 'changing.bin'
    path.write_bytes(b'a' * (CHUNK + 4))
    start, _ = relay.rpc('download_start', {'path': path.name})
    first, _ = relay.rpc('download_chunk', {'transfer': start['transfer'], 'offset': 0})
    assert not first['done']
    if change == 'append':
        with path.open('ab') as stream:
            stream.write(b'extra')
    elif change == 'rewrite':
        import os
        before = path.stat()
        path.write_bytes(b'b' * before.st_size)
        os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns + 10_000_000_000))
    else:
        path.write_bytes(b'')
    result, _ = relay.rpc('download_chunk', {'transfer': start['transfer'], 'offset': CHUNK})
    assert not result['ok'] and 'data' not in result and 'sha256' not in result
    assert not relay.bridge.transfers


def test_reviewed_source_zip_round_trip_over_encrypted_relay(relay, tmp_path, monkeypatch):
    from yaa_lite.config import Settings
    from yaa_lite.remote.relay_protocol import unb64
    from yaa_lite.remote.service import RemoteAssistant
    from yaa_lite.storage.db import ChatDB

    mobile = relay.bridge.server
    private = tmp_path / 'private'
    private.mkdir()
    monkeypatch.setattr('yaa_lite.remote.service.data_dir', lambda: private)
    settings = Settings(remote_desktop_enabled=True, remote_files_root=str(relay.folder))
    mobile.handler = RemoteAssistant(ChatDB(private / 'chat.db'), settings, None, SimpleNamespace(),
                                     mobile.publish, private / 'state', controller=SimpleNamespace())

    def api(path, body=None):
        response, _ = relay.rpc('http', http_args('GET' if body is None else 'POST', path, body))
        assert response['status'] == (200 if body is None else 202)
        return json.loads(unb64(response['body']))

    api('/v1/messages', {'text': 'أنشئ مشروع بايثون باسم relay_demo'})
    wait_for(lambda: mobile._events and mobile._events[-1]['type'] == 'approval')
    preview = api('/v1/events')['events'][-1]
    assert not list(relay.folder.iterdir())
    approval = {'token': preview['token'], 'approve': True}
    api('/v1/approvals', approval)
    api('/v1/approvals', approval)
    mobile._jobs.join()
    events = api('/v1/events')['events']
    receipt, = [event for event in events if 'source_path' in event]
    assert receipt['source_path'] == 'relay_demo-source.zip'
    assert 'download_path' not in receipt
    assert receipt['source_sha256'] in preview['text']
    start, _ = relay.rpc('download_start', {'path': receipt['source_path']})
    chunk, _ = relay.rpc('download_chunk', {'transfer': start['transfer'], 'offset': 0})
    data = unb64(chunk['data'])
    assert chunk['done'] and len(data) == receipt['source_size']
    assert hashlib.sha256(data).hexdigest() == receipt['source_sha256']
    assert zipfile.is_zipfile(io.BytesIO(data))
    assert 'relay_demo' not in repr(relay.broker.channels)

    report = {'nonce': receipt['source_receipt'], 'sha256': receipt['source_sha256'], 'size': len(data)}

    def submit(body, expected):
        reply, _ = relay.rpc('http', http_args('POST', '/v1/source-receipt', body))
        assert reply['status'] == expected
        if expected == 200:
            record = json.loads(unb64(reply['body']))
            assert record['recorded'] is True and record['job_id']

    submit(dict(report, size=True), 400)
    submit(dict(report, path='private'), 400)
    submit(dict(report, size=len(data) + 1), 409)
    submit(dict(report, sha256='0' * 64), 409)
    submit(report, 200)
    submit(report, 200)
    api('/v1/messages', {'text': '/source_status relay_demo'})
    mobile._jobs.join()
    assert 'أبلغ الهاتف' in api('/v1/events')['events'][-1]['text']
    assert report['nonce'] not in repr(relay.broker.channels)
    api('/v1/messages', {'text': '/verify_source_zip relay_demo'})
    mobile._jobs.join()
    newer = api('/v1/events')['events'][-1]
    api('/v1/approvals', {'token': newer['token'], 'approve': True})
    mobile._jobs.join()
    latest = api('/v1/events')['events'][-1]
    assert latest['source_receipt'] != report['nonce']
    submit(report, 409)
    api('/v1/messages', {'text': '/source_status relay_demo'})
    mobile._jobs.join()
    assert 'لا يوجد إيصال حديث' in api('/v1/events')['events'][-1]['text']
    submit(dict(report, nonce=latest['source_receipt']), 200)
