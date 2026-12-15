from __future__ import annotations

import hmac
import json
import re
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable


class BrowserBridge:
    """Local command bridge for the optional normal-browser extension.

    The bridge never exposes a public network socket: it binds only to
    127.0.0.1. Commands are allow-listed by the extension and results are
    returned by an opaque command id.
    """

    def __init__(self, port: int = 8765, activity: Callable[[str, str], None] | None = None, auth_token: str = ""):
        self.port = port
        self.activity = activity or (lambda *_: None)
        self._auth_token = self._validate_auth_token(auth_token) if auth_token else ""
        self.server: ThreadingHTTPServer | None = None
        self.thread: threading.Thread | None = None
        self.last_seen = 0.0
        self.browser = ""
        self.tabs = 0
        self._lock = threading.RLock()
        self._lifecycle = threading.RLock()
        self._commands: list[dict] = []
        self._pairing_epoch = uuid.uuid4().hex
        self._delivery_guards: dict[str, Callable[[], bool]] = {}
        self._results: dict[str, dict] = {}
        self._result_events: dict[str, threading.Event] = {}
        self._delivered_until: dict[str, float] = {}

    @staticmethod
    def _validate_auth_token(token: str) -> str:
        value = str(token or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9_-]{32,128}", value):
            raise ValueError("Invalid browser bridge token")
        return value

    def set_auth_token(self, token: str) -> None:
        """Rotate the extension credential and invalidate the old browser session."""
        value = self._validate_auth_token(token)
        with self._lock:
            self._auth_token = value
            self.last_seen = 0.0
            self.browser = ""
            self.tabs = 0
            self._commands.clear()
            self._delivery_guards.clear()
            self._pairing_epoch = uuid.uuid4().hex
            self._delivered_until.clear()
            for command_id, event in list(self._result_events.items()):
                self._results[command_id] = {"ok": False, "error": "Browser bridge token rotated"}
                event.set()

    @property
    def pairing_epoch(self) -> str:
        with self._lock:
            return self._pairing_epoch

    @property
    def connected(self) -> bool:
        return bool(self.last_seen and time.time() - self.last_seen < 10)

    def status_text(self) -> str:
        if not self.connected:
            return "not_connected"
        return f"connected — {self.browser or 'browser'} — {self.tabs} tab(s)"

    def queue_command(self, action: str, **arguments) -> str:
        if action not in {"open_url", "active_page", "extract_links", "click_text", "click_selector", "type_selector", "probe_url", "discover_facebook_groups", "facebook_session", "facebook_page_results", "open_facebook_page_result", "prepare_chatgpt_draft", "apply_chatgpt_draft"}:
            raise ValueError(f"Browser action not allowed: {action}")
        if action == "discover_facebook_groups":
            arguments["limit"] = max(1, min(int(arguments.get("limit", 500)), 1000))
            arguments["deep"] = bool(arguments.get("deep", False))
        cid = uuid.uuid4().hex
        cmd = {"id": cid, "action": action, "arguments": arguments, "created_at": time.time()}
        with self._lock:
            self._commands.append(cmd)
            self._result_events[cid] = threading.Event()
        self.activity("browser_command_queued", f"{action}; id={cid[:8]}")
        return cid

    def execute(self, action: str, timeout: float = 15.0, *,
                delivery_guard: Callable[[], bool] | None = None, **arguments) -> dict:
        # Install the deadline while holding the same lock used by the HTTP
        # poller, so a queued command cannot escape before its expiry is set.
        with self._lock:
            if not self.connected:
                raise RuntimeError("Normal browser extension is not connected")
            cid = self.queue_command(action, **arguments)
            event = self._result_events[cid]
            if delivery_guard is not None:
                self._delivery_guards[cid] = delivery_guard
            duration = max(1.0, float(timeout))
            for command in self._commands:
                if command["id"] == cid:
                    command["expires_at"] = time.time() + duration
                    break
        try:
            if not event.wait(timeout=duration):
                raise TimeoutError(f"Browser command timed out: {action}")
            with self._lock:
                return self._results.pop(cid, {"ok": False, "error": "missing result"})
        finally:
            # A timed-out click/type/open must never run on a later poll. Results
            # arriving after timeout are ignored by the HTTP handler too.
            with self._lock:
                self._commands = [c for c in self._commands if c["id"] != cid]
                self._results.pop(cid, None)
                self._result_events.pop(cid, None)
                self._delivered_until.pop(cid, None)
                self._delivery_guards.pop(cid, None)

    def start(self) -> bool:
        with self._lifecycle:
            return self._start()

    def _start(self) -> bool:
        if self.thread and self.thread.is_alive():
            return True
        bridge = self

        class Handler(BaseHTTPRequestHandler):
            def setup(self):
                super().setup()
                self.connection.settimeout(10)

            # Require both an extension origin and the random per-install bearer token.
            # Origin alone is not authentication; local processes can forge it.
            def _allowed(self):
                origin = self.headers.get('Origin', '')
                if not re.fullmatch(r'(?:chrome-extension|moz-extension)://[a-zA-Z0-9-]+', origin):
                    return False
                supplied = self.headers.get('X-YAA-Token', '')
                with bridge._lock:
                    # Request threads can outlive shutdown and overlap a new listener.
                    if self.server is not bridge.server:
                        return False
                    expected = bridge._auth_token
                    return bool(expected and supplied and hmac.compare_digest(supplied, expected))

            def _cors(self):
                origin = self.headers.get('Origin', '')
                if re.fullmatch(r'(?:chrome-extension|moz-extension)://[a-zA-Z0-9-]+', origin):
                    self.send_header('Access-Control-Allow-Origin', origin)
                    self.send_header('Vary', 'Origin')

            def _send(self, code: int, payload: dict):
                raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self._cors()
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_OPTIONS(self):  # noqa: N802
                origin = self.headers.get('Origin', '')
                if not re.fullmatch(r'(?:chrome-extension|moz-extension)://[a-zA-Z0-9-]+', origin):
                    return self._send(403, {'ok': False})
                self.send_response(204)
                self._cors()
                self.send_header("Access-Control-Allow-Headers", "content-type,x-yaa-token")
                self.send_header("Access-Control-Allow-Methods", "GET,POST,OPTIONS")
                self.end_headers()

            def do_GET(self):  # noqa: N802
                if not self._allowed():
                    return self._send(403, {'ok': False})
                if self.path == "/ping":
                    with bridge._lock:
                        if not self._allowed():
                            return self._send(403, {'ok': False})
                        connected = bridge.connected
                    return self._send(200, {"ok": True, "app": "Your Assistant Agent", "connected": connected})
                if self.path == "/next-command":
                    with bridge._lock:
                        if not self._allowed():
                            return self._send(403, {'ok': False})
                        # Drop commands that have become too old before the extension sees them.
                        now = time.time()
                        bridge._commands = [c for c in bridge._commands
                                            if now < c.get("expires_at", c.get("created_at", now) + 60)]
                        cmd = bridge._commands.pop(0) if bridge._commands else None
                        if cmd:
                            cid = cmd["id"]
                            guard = bridge._delivery_guards.pop(cid, None)
                            # Never serialize callbacks. Drafts require a live check at dequeue.
                            allowed = cmd["action"] != "apply_chatgpt_draft"
                            if guard is not None:
                                try:
                                    allowed = guard() is True
                                except Exception:
                                    allowed = False
                            if not allowed:
                                bridge._results[cid] = {"ok": False, "error": "draft_changed"}
                                bridge._result_events[cid].set()
                                cmd = None
                        if cmd:
                            bridge._delivered_until[cmd["id"]] = cmd.get("expires_at", cmd["created_at"] + 60)
                    return self._send(200, {"ok": True, "command": cmd})
                return self._send(404, {"ok": False})

            def do_POST(self):  # noqa: N802
                if not self._allowed():
                    return self._send(403, {'ok': False})
                if self.path not in {"/hello", "/command-result", "/next-command"}:
                    return self._send(404, {"ok": False})
                lengths = self.headers.get_all("Content-Length") or []
                if (self.headers.get("Transfer-Encoding") is not None or len(lengths) != 1
                        or not re.fullmatch(r"[0-9]{1,10}", lengths[0])):
                    return self._send(400, {"ok": False})
                size = int(lengths[0])
                if size > 1024 * 1024:
                    return self._send(413, {"ok": False})
                content_type = self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
                if content_type != "application/json":
                    return self._send(415, {"ok": False})
                try:
                    raw = self.rfile.read(size)
                    body = json.loads(raw) if len(raw) == size else None
                except (ValueError, OSError, RecursionError):
                    return self._send(400, {"ok": False})
                if not isinstance(body, dict):
                    return self._send(400, {"ok": False})
                if self.path == "/next-command":
                    if body:
                        return self._send(400, {"ok": False})
                    return self.do_GET()
                if self.path == "/hello":
                    browser = body.get("browser", "")
                    tabs = body.get("tabs", 0)
                    if not isinstance(browser, str) or type(tabs) is not int or tabs < 0:
                        return self._send(400, {"ok": False})
                    with bridge._lock:
                        if not self._allowed():
                            return self._send(403, {'ok': False})
                        was_connected = bridge.connected
                        bridge.last_seen = time.time()
                        bridge.browser = browser[:80]
                        bridge.tabs = tabs
                    if not was_connected:
                        bridge.activity("browser_extension_connected", bridge.status_text())
                    return self._send(200, {"ok": True})
                cid = body.get("id")
                result = body.get("result")
                if not isinstance(cid, str) or not cid or not isinstance(result, dict):
                    return self._send(400, {"ok": False})
                with bridge._lock:
                    if not self._allowed():
                        return self._send(403, {'ok': False})
                    event = bridge._result_events.get(cid)
                    deadline = bridge._delivered_until.get(cid)
                    accepted = event is not None and deadline is not None and time.time() < deadline
                    if accepted:
                        bridge._delivered_until.pop(cid)
                        bridge._results[cid] = result
                        event.set()
                if not accepted:
                    # Acknowledge harmless repeats so the extension clears its pending result.
                    return self._send(200, {"ok": True, "ignored": True})
                bridge.activity("browser_command_result", f"id={cid[:8]}; ok={bool(result.get('ok'))}")
                return self._send(200, {"ok": True})

            def log_message(self, fmt, *args):
                return

        try:
            self.server = ThreadingHTTPServer(("127.0.0.1", self.port), Handler)
            self.port = self.server.server_address[1]
        except OSError:
            self.activity("browser_bridge_error", f"port={self.port}; unavailable")
            return False
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True, name="yaa-browser-bridge")
        self.thread.start()
        self.activity("browser_bridge_started", f"127.0.0.1:{self.port}")
        return True

    def stop(self) -> None:
        with self._lifecycle:
            self._stop()

    def _stop(self) -> None:
        with self._lock:
            server, self.server = self.server, None
            self.thread = None
            self.browser = ""
            self.tabs = 0
            self._pairing_epoch = uuid.uuid4().hex
            self.last_seen = 0.0
            self._commands.clear()
            self._delivery_guards.clear()
            self._delivered_until.clear()
            for cid, event in self._result_events.items():
                self._results[cid] = {"ok": False, "error": "bridge_stopped"}
                event.set()
        if server:
            try:
                server.shutdown()
            finally:
                server.server_close()
