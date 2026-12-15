"""Opt-in integration with the unpacked extension, only on an isolated test host."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import secrets
from tempfile import TemporaryDirectory
from threading import Thread
import time

import pytest
from playwright.sync_api import sync_playwright

from yaa_lite.browser_bridge.server import BrowserBridge

EXTENSION = Path(__file__).resolve().parents[1] / "browser_extension"
MESSAGE = "مرحبا Chromium"


class LocalPage(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(b'<title>Local</title><input id="field"><button>Copy</button><output></output>'
                         b'<script>document.querySelector("button").onclick=()=>{'
                         b'document.querySelector("output").textContent=document.querySelector("input").value}</script>')

    def log_message(self, *args):
        pass


def wait_connected(bridge):
    deadline = time.monotonic() + 12
    while not bridge.connected and time.monotonic() < deadline:
        time.sleep(.1)
    assert bridge.connected


@pytest.mark.skipif(os.getenv("YAA_TEST_CHROMIUM") != "1", reason="Requires isolated Chromium and port 8765")
def test_real_extension_pair_interact_rotate_and_restart():
    token = secrets.token_urlsafe(32)
    bridge = BrowserBridge(auth_token=token)
    assert bridge.start()
    try:
        with ThreadingHTTPServer(("127.0.0.1", 0), LocalPage) as site, TemporaryDirectory() as profile, sync_playwright() as pw:
            thread = Thread(target=site.serve_forever, daemon=True)
            thread.start()
            url = f"http://127.0.0.1:{site.server_port}/"
            try:
                for first in (True, False):
                    context = pw.chromium.launch_persistent_context(
                        profile, channel="chromium", headless=True, timeout=30000,
                        args=[f"--disable-extensions-except={EXTENSION}", f"--load-extension={EXTENSION}",
                              "--disable-background-networking",
                              "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"])
                    try:
                        worker = (context.service_workers or
                                  [context.wait_for_event("serviceworker", timeout=12000)])[0]
                        options = context.pages[0]
                        options.goto(worker.url.rsplit("/", 1)[0] + "/options.html")
                        options.wait_for_function("document.querySelector('#save') !== null")
                        if first:
                            options.locator("#token").fill(token)
                            options.locator("#save").click()
                            options.wait_for_function("document.querySelector('#status').textContent.startsWith('Token saved')")
                        wait_connected(bridge)
                        with context.expect_page(timeout=12000) as opened:
                            assert bridge.execute("open_url", url=url, timeout=8)["ok"]
                        page = opened.value
                        page.wait_for_selector("#field", timeout=5000)
                        assert bridge.execute("type_selector", selector="#field", value=MESSAGE)["ok"]
                        assert bridge.execute("click_selector", selector="button")["ok"]
                        assert page.locator("output").inner_text() == MESSAGE
                        assert MESSAGE in bridge.execute("active_page")["text"]
                        if first:
                            token = secrets.token_urlsafe(32)
                            bridge.set_auth_token(token)
                            options.bring_to_front()
                            options.wait_for_timeout(4000)
                            assert not bridge.connected
                            options.locator("#token").fill(token)
                            options.locator("#save").click()
                            wait_connected(bridge)
                    finally:
                        context.close()
                    if first:
                        bridge.stop()
                        bridge = BrowserBridge(auth_token=token)
                        assert bridge.start()
            finally:
                site.shutdown()
                thread.join()
    finally:
        bridge.stop()
