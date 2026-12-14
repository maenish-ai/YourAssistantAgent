"""Synthetic read-only desktop responses for the Android adb reverse CI test."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import secrets
import socketserver
import tempfile
from urllib.parse import parse_qs, urlsplit

from yaa_lite.remote.home import tls_context
from yaa_lite.security.manager import SecurityManager


EPOCH = "0" * 31 + "1"
EVENT = {"id": 1, "type": "message", "text": "مرحبا من الكمبيوتر • Desktop ready"}
CAPABILITIES = dict.fromkeys((
    "desktop", "files", "computer_ai", "task_status", "task_queue", "task_queue_read",
    "dictation", "desktop_text", "window_control", "live_audio_preview",
), False)


class LoopbackServer(ThreadingHTTPServer):
    def server_bind(self):
        # Avoid HTTPServer's reverse DNS lookup.
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address

    def handle_error(self, request, client_address):
        # Rejected certificate pins can cause a client to close TLS early.
        pass


class Handler(BaseHTTPRequestHandler):
    timeout = 5

    def log_message(self, *args):
        pass

    def respond(self, status, data):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.headers.get_all("Authorization") != ["Bearer " + "A" * 43]:
            return self.respond(401, {"error": "unauthorized"})
        if self.path == "/v1/capabilities":
            return self.respond(200, CAPABILITIES)
        url = urlsplit(self.path)
        if url.path != "/v1/events":
            return self.respond(404, {"error": "not_found"})
        query = parse_qs(url.query, keep_blank_values=True)
        after = query.get("after")
        if after == ["503"]:
            return self.respond(503, {"error": "temporarily_unavailable"})
        if after not in (["0"], ["1"]) or set(query) - {"after", "epoch"}:
            return self.respond(400, {"error": "invalid_cursor"})
        reset = query.get("epoch", [EPOCH]) != [EPOCH]
        self.respond(200, {
            "events": [EVENT] if reset or after == ["0"] else [],
            "cursor": 1, "epoch": EPOCH, "reset": reset, "has_more": False,
        })


def main():
    with tempfile.TemporaryDirectory() as directory:
        security = SecurityManager(Path(directory))
        security.setup(secrets.token_urlsafe(32))
        context, fingerprint = tls_context(security)
    with LoopbackServer(("127.0.0.1", 0), Handler) as server:
        server.socket = context.wrap_socket(server.socket, server_side=True, do_handshake_on_connect=False)
        print(server.server_port, fingerprint, flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
