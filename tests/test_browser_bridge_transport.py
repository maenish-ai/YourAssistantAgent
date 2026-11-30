"""Exercise the real loopback transport without a browser or Facebook account."""
from concurrent.futures import ThreadPoolExecutor
import json
import threading
import time
from urllib.request import Request, urlopen
from urllib.error import HTTPError

import pytest

from yaa_lite.browser_bridge.server import BrowserBridge, CHROME_EXTENSION_ORIGIN


def request(bridge, path, data=None):
    raw = json.dumps(data).encode() if data is not None else None
    with urlopen(Request(f"http://127.0.0.1:{bridge.port}{path}", data=raw,
                         headers={"Content-Type": "application/json", "X-YAA-Bridge": "1", "Origin": CHROME_EXTENSION_ORIGIN}), timeout=2) as response:
        return json.load(response)


@pytest.fixture
def bridge():
    instance = BrowserBridge(port=0)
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
    with pytest.raises(HTTPError) as denied:
        urlopen(Request(url, headers={'Origin':'https://attacker.example', 'X-YAA-Bridge':'1'}), timeout=2)
    assert denied.value.code == 403
    with pytest.raises(HTTPError) as denied_no_marker:
        urlopen(Request(url), timeout=2)
    assert denied_no_marker.value.code == 403
    assert request(bridge, '/next-command')['command']['action'] == 'open_url'


def test_extension_preflight_is_scoped_and_untrusted_origin_is_denied(bridge):
    url = f'http://127.0.0.1:{bridge.port}/hello'
    with pytest.raises(HTTPError) as denied:
        urlopen(Request(url, method='OPTIONS', headers={'Origin':'https://attacker.example'}), timeout=2)
    assert denied.value.code == 403
    with pytest.raises(HTTPError) as denied_other_extension:
        urlopen(Request(url, method='OPTIONS', headers={'Origin':'chrome-extension://abc123'}), timeout=2)
    assert denied_other_extension.value.code == 403
    with urlopen(Request(url, method='OPTIONS', headers={'Origin':CHROME_EXTENSION_ORIGIN}), timeout=2) as response:
        assert response.status == 204
        assert response.headers['Access-Control-Allow-Origin'] == CHROME_EXTENSION_ORIGIN


def test_oversized_post_is_rejected_before_reading_body(bridge):
    url = f'http://127.0.0.1:{bridge.port}/hello'
    request = Request(url, data=b'{}', headers={
        'Content-Length': str(1024 * 1024 + 1), 'X-YAA-Bridge': '1',
        'Origin': CHROME_EXTENSION_ORIGIN, 'Content-Type': 'application/json'})
    with pytest.raises(HTTPError) as denied:
        urlopen(request, timeout=2)
    assert denied.value.code == 413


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


def test_other_extension_cannot_poll_or_submit_a_fabricated_result(bridge):
    url = f'http://127.0.0.1:{bridge.port}'
    command_id = bridge.queue_command("active_page")
    with pytest.raises(HTTPError) as denied_poll:
        urlopen(Request(url + "/next-command", headers={
            "Origin": "chrome-extension://untrustedextension",
            "X-YAA-Bridge": "1",
        }), timeout=2)
    assert denied_poll.value.code == 403
    with pytest.raises(HTTPError) as denied_result:
        urlopen(Request(url + "/command-result",
                        data=json.dumps({"id": command_id, "result": {"ok": True}}).encode(),
                        headers={"Origin": "chrome-extension://untrustedextension",
                                 "X-YAA-Bridge": "1", "Content-Type": "application/json"}), timeout=2)
    assert denied_result.value.code == 403
    assert request(bridge, "/next-command")["command"]["id"] == command_id


def test_requests_without_browser_origin_are_rejected(bridge):
    url = f'http://127.0.0.1:{bridge.port}/next-command'
    with pytest.raises(HTTPError) as denied:
        urlopen(Request(url, headers={"X-YAA-Bridge": "1"}), timeout=2)
    assert denied.value.code == 403
