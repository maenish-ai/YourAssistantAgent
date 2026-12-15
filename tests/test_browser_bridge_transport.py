"""Exercise the real loopback transport without a browser or Facebook account."""
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
import json
import threading
import time
from urllib.request import Request, urlopen
from urllib.error import HTTPError

import pytest

from yaa_lite.browser_bridge.server import BrowserBridge

TEST_TOKEN = "A" * 43


def request(bridge, path, data=None, *, origin="chrome-extension://test-extension", token=TEST_TOKEN):
    raw = json.dumps(data).encode() if data is not None else None
    headers = {"Content-Type": "application/json", "Origin": origin}
    if token is not None:
        headers["X-YAA-Token"] = token
    with urlopen(Request(f"http://127.0.0.1:{bridge.port}{path}", data=raw,
                         headers=headers), timeout=2) as response:
        return json.load(response)


@pytest.fixture
def bridge():
    instance = BrowserBridge(port=0, auth_token=TEST_TOKEN)
    assert instance.start()
    request(instance, "/hello", {"browser": "test browser", "tabs": 2})
    yield instance
    instance.stop()


def next_command(bridge):
    deadline = time.monotonic() + 2
    while time.monotonic() < deadline:
        command = request(bridge, "/next-command")["command"]
        if command:
            return command
        threading.Event().wait(.005)
    raise AssertionError("No command queued")


def test_discovery_works_without_launcher_monkey_patches(bridge):
    with ThreadPoolExecutor() as executor:
        pending = executor.submit(bridge.execute, "discover_facebook_groups", limit=9000, deep=True)
        command = next_command(bridge)
        assert command["arguments"] == {"limit": 1000, "deep": True}
        assert command["expires_at"] > time.time()
        response = {"ok": True, "groups": [{"name": "My group", "url": "https://www.facebook.com/groups/123"}]}
        request(bridge, "/command-result", {"id": command["id"], "result": response})
        assert pending.result(timeout=2) == response
    assert not bridge._commands
    assert not bridge._results
    assert not bridge._result_events


def test_timed_out_click_is_removed_and_late_result_is_ignored(bridge):
    with pytest.raises(TimeoutError):
        bridge.execute("click_text", text="Post", timeout=.01)
    assert request(bridge, "/next-command")["command"] is None
    result = request(bridge, "/command-result", {"id": "expired-id", "result": {"ok": True}})
    assert result["ignored"]
    assert not bridge._results
    assert not bridge._result_events


def test_session_probe_result_round_trip(bridge):
    with ThreadPoolExecutor() as executor:
        pending = executor.submit(bridge.execute, "facebook_session")
        command = next_command(bridge)
        assert command["action"] == "facebook_session"
        result = {"ok": True, "status": "not_connected"}
        request(bridge, "/command-result", {"id": command["id"], "result": result})
        assert pending.result(timeout=2) == result


def test_non_allowlisted_command_is_rejected(bridge):
    with pytest.raises(ValueError):
        bridge.execute("eval", script="alert('no')")


def test_web_origin_cannot_drain_commands_or_spoof_extension(bridge):
    url = f'http://127.0.0.1:{bridge.port}/next-command'
    bridge.queue_command('open_url', url='https://example.com')
    with pytest.raises(HTTPError) as denied_origin:
        urlopen(Request(url, headers={'Origin':'https://attacker.example', 'X-YAA-Token':TEST_TOKEN}), timeout=2)
    assert denied_origin.value.code == 403
    with pytest.raises(HTTPError) as denied_token:
        urlopen(Request(url, headers={'Origin':'chrome-extension://test-extension'}), timeout=2)
    assert denied_token.value.code == 403
    assert request(bridge, '/next-command')['command']['action'] == 'open_url'


def test_extension_preflight_is_scoped_and_untrusted_origin_is_denied(bridge):
    url = f'http://127.0.0.1:{bridge.port}/hello'
    with pytest.raises(HTTPError) as denied:
        urlopen(Request(url, method='OPTIONS', headers={'Origin':'https://attacker.example'}), timeout=2)
    assert denied.value.code == 403
    with urlopen(Request(url, method='OPTIONS', headers={'Origin':'chrome-extension://abc123'}), timeout=2) as response:
        assert response.status == 204
        assert response.headers['Access-Control-Allow-Origin'] == 'chrome-extension://abc123'
        assert 'x-yaa-token' in response.headers['Access-Control-Allow-Headers'].lower()


def test_oversized_post_is_rejected_before_reading_body(bridge):
    # Send headers alone and keep the write side open: a server that tries to
    # consume even one body byte cannot answer this request before the timeout.
    # This also avoids Winsock resetting a connection closed with unread data,
    # which can otherwise hide an already-sent 413 from urllib.
    before = (bridge.last_seen, bridge.browser, bridge.tabs)
    connection = HTTPConnection('127.0.0.1', bridge.port, timeout=2)
    try:
        connection.putrequest('POST', '/hello')
        connection.putheader('Content-Length', str(1024 * 1024 + 1))
        connection.putheader('Origin', 'chrome-extension://test-extension')
        connection.putheader('X-YAA-Token', TEST_TOKEN)
        connection.putheader('Content-Type', 'application/json')
        connection.endheaders()
        with connection.getresponse() as denied:
            assert denied.status == 413
            assert json.load(denied) == {'ok': False}
    finally:
        connection.close()
    assert (bridge.last_seen, bridge.browser, bridge.tabs) == before
    assert request(bridge, '/ping')['connected']


def test_result_is_accepted_only_after_dispatch_and_only_once(bridge):
    command_id = bridge.queue_command("active_page")
    first_result = {"ok": True, "title": "Original observation"}
    different_result = {"ok": False, "error": "Duplicate observation"}
    assert request(bridge, "/command-result", {"id": command_id, "result": first_result})["ignored"]
    assert not bridge._results

    assert next_command(bridge)["id"] == command_id
    assert request(bridge, "/command-result", {"id": command_id, "result": first_result}) == {"ok": True}
    assert request(bridge, "/command-result", {"id": command_id, "result": different_result})["ignored"]
    assert bridge._results[command_id] == first_result


def test_malformed_hello_does_not_mark_extension_connected(bridge):
    seen = bridge.last_seen
    for data in ({"tabs": "unknown"}, {"tabs": True}, {"tabs": -1}, {"browser": []}):
        with pytest.raises(HTTPError) as denied:
            request(bridge, "/hello", data)
        assert denied.value.code == 400
    assert bridge.last_seen == seen
    assert bridge.tabs == 2
    assert bridge.browser == "test browser"


def test_route_prefix_mismatches_do_not_dispatch_commands(bridge):
    command_id = bridge.queue_command("active_page")
    with pytest.raises(HTTPError) as denied:
        request(bridge, "/next-command-extra")
    assert denied.value.code == 404
    assert next_command(bridge)["id"] == command_id


def test_token_rotation_invalidates_old_extension_session_and_queued_commands(bridge):
    bridge.queue_command('active_page')
    new_token = "B" * 43
    bridge.set_auth_token(new_token)
    assert not bridge.connected
    url = f'http://127.0.0.1:{bridge.port}/ping'
    with pytest.raises(HTTPError) as denied:
        urlopen(Request(url, headers={
            'Origin': 'chrome-extension://test-extension',
            'X-YAA-Token': TEST_TOKEN,
        }), timeout=2)
    assert denied.value.code == 403
    assert request(bridge, '/hello', {'browser': 'new token browser', 'tabs': 1}, token=new_token) == {'ok': True}
    assert request(bridge, '/next-command', token=new_token)['command'] is None


def test_bridge_without_encrypted_token_fails_closed():
    instance = BrowserBridge(port=0)
    assert instance.start()
    try:
        url = f'http://127.0.0.1:{instance.port}/ping'
        with pytest.raises(HTTPError) as denied:
            urlopen(Request(url, headers={
                'Origin': 'chrome-extension://test-extension',
                'X-YAA-Token': TEST_TOKEN,
            }), timeout=2)
        assert denied.value.code == 403
    finally:
        instance.stop()


@pytest.mark.parametrize('decision', [False, 1, None, 'error'])
def test_recheck_draft_permission_before_delivery(bridge, decision):
    queued = threading.Event()
    bridge.activity = lambda event, details: queued.set() if event == 'browser_command_queued' else None

    def guard():
        if decision == 'error':
            raise RuntimeError('private detail')
        return decision

    with ThreadPoolExecutor() as executor:
        work = executor.submit(bridge.execute, 'apply_chatgpt_draft', text='private', nonce='a'*32,
                               delivery_guard=guard if decision is not None else None, timeout=3)
        assert queued.wait(2)
        assert request(bridge, '/next-command') == {'ok': True, 'command': None}
        assert work.result(timeout=2) == {'ok': False, 'error': 'draft_changed'}
    assert not bridge._delivery_guards and not bridge._commands


def test_delivery_guard_is_never_serialized(bridge):
    with ThreadPoolExecutor() as executor:
        work = executor.submit(bridge.execute, 'apply_chatgpt_draft', text='draft', nonce='b'*32,
                               delivery_guard=lambda: True, timeout=3)
        message = next_command(bridge)
        assert message['arguments'] == {'text': 'draft', 'nonce': 'b'*32}
        request(bridge, '/command-result', {'id': message['id'], 'result': {'ok': True}})
        assert work.result(timeout=2) == {'ok': True}
    assert not bridge._delivery_guards


def test_old_hello_cannot_reconnect_restarted_listener(bridge, monkeypatch):
    # Pause a real request after authentication, before it can publish its hello.
    old_body = {"browser": "previous listener", "tabs": 17}
    old_payload = json.dumps(old_body).encode()
    parsing, resume = threading.Event(), threading.Event()
    loads = json.loads

    def delayed_loads(raw, *args, **kwargs):
        if raw == old_payload:
            parsing.set()
            assert resume.wait(8)
        return loads(raw, *args, **kwargs)

    monkeypatch.setattr(json, 'loads', delayed_loads)
    with ThreadPoolExecutor(max_workers=1) as pool:
        old = pool.submit(request, bridge, '/hello', old_body)
        try:
            assert parsing.wait(3)
            bridge.stop()
            bridge.port = 0
            assert bridge.start()
        finally:
            resume.set()
        with pytest.raises(HTTPError) as denied:
            old.result(timeout=3)
        assert denied.value.code == 403
    assert not bridge.connected
    assert bridge.browser == '' and bridge.tabs == 0
    assert request(bridge, '/hello', {'browser': 'fresh', 'tabs': 1}) == {'ok': True}
    assert bridge.connected and bridge.browser == 'fresh'


def test_stop_wakes_waiter_and_restart_requires_new_hello(bridge):
    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(bridge.execute, 'active_page', timeout=10)
        command = next_command(bridge)
        bridge.stop()
        assert pending.result(timeout=2) == {'ok': False, 'error': 'bridge_stopped'}
    assert bridge.start()
    with pytest.raises(RuntimeError, match='not connected'):
        bridge.execute('active_page')
    result = {'id': command['id'], 'result': {'ok': True}}
    assert request(bridge, '/command-result', result)['ignored']
    assert request(bridge, '/next-command')['command'] is None


def test_post_poll_requires_extension_origin_and_empty_payload(bridge):
    cid = bridge.queue_command("active_page")
    for origin, data, expected in [
        ("https://example.org", {}, 403),
        ("chrome-extension://test-extension", {"unexpected": True}, 400),
    ]:
        with pytest.raises(HTTPError) as rejected:
            request(bridge, "/next-command", data, origin=origin)
        assert rejected.value.code == expected
    assert request(bridge, "/next-command", {})["command"]["id"] == cid
    assert request(bridge, "/next-command")["command"] is None
