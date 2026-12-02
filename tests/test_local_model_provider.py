from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading

import pytest

from yaa_lite.ai.profiles import QWEN
from yaa_lite.ai.runtime import LocalAIError, LocalAIRuntime
from yaa_lite.remote.diagnostics import failure_report


def test_opt_in_local_model_uses_only_loopback_and_validates_completion(monkeypatch):
    received = []

    class Server(BaseHTTPRequestHandler):
        def do_POST(self):
            payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            received.append((self.path, self.headers.get("Authorization"), payload))
            if len(received) == 3:
                self.send_response(307)
                self.send_header("Location", "/unexpected")
                self.end_headers()
                return
            message = {"content": "ready"}
            if len(received) == 2:
                message = {"content": "", "tool_calls": [{"type": "function", "function": {
                    "name": "list_windows", "arguments": "{}",
                }}]}
            finish_reason = "tool_calls" if len(received) == 2 else "stop"
            encoded = json.dumps({"choices": [{"finish_reason": finish_reason, "message": message}]}).encode()
            self.send_response(200)
            self.end_headers()
            self.wfile.write(encoded)

        def log_message(self, *_):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Server) as server:
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            monkeypatch.setenv("YAA_LOCAL_MODEL", "local-test")
            monkeypatch.setenv("YAA_LOCAL_PORT", str(server.server_port))
            monkeypatch.setenv("GROQ_API_KEY", "cloud-key-must-not-be-sent")
            monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:1")
            runtime = LocalAIRuntime(retry_count=0)
            assert runtime.loaded_profile is None
            runtime.ensure_started(QWEN)
            assert runtime.loaded_profile == "local-test"
            tools = [{"type": "function", "function": {"name": "list_windows"}}]
            turn = runtime.native_turn(QWEN, [], tools, 256, 10, status=lambda _: None)
            assert turn["tool_calls"][0]["name"] == "list_windows"
            with pytest.raises(LocalAIError) as error:
                runtime.native_turn(QWEN, [], None, 256, 10)
            assert failure_report(error.value)["code"] == "local_unavailable"
            assert len(received) == 3
            assert all(path == "/v1/chat/completions" and auth is None for path, auth, _ in received)
            payload = received[1][2]
            assert payload["model"] == "local-test"
            assert payload["tools"] == tools
            assert payload["max_tokens"] == 1024
            assert "reasoning_effort" not in payload and "max_completion_tokens" not in payload
        finally:
            server.shutdown()
            worker.join(2)


def test_invalid_local_port_fails_without_cloud_fallback(monkeypatch):
    monkeypatch.setenv("YAA_LOCAL_MODEL", "local-test")
    monkeypatch.setenv("YAA_LOCAL_PORT", "https://untrusted.invalid")
    runtime = LocalAIRuntime(retry_count=0)
    with pytest.raises(LocalAIError) as error:
        runtime.ensure_started(QWEN)
    assert failure_report(error.value)["code"] == "local_configuration"
    assert runtime.loaded_profile is None
