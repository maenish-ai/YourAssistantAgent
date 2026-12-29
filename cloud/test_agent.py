import http.client
import json
import tempfile
import threading
import unittest
from unittest.mock import patch
import agent


class TestJobs(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        agent.DB = temp.name + "/jobs"
        agent.TOKEN = "t" * 40
        agent.init()
        server = agent.ThreadingHTTPServer(("127.0.0.1", 0), agent.Handler)
        self.port = server.server_port
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

    def call(self, prompt=None, token="t"*40):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3)
        conn.request("GET" if prompt is None else "PUT", "/jobs/" + "a"*36,
                     prompt.encode() if prompt is not None else None, {"Authorization":"Bearer "+token})
        response = conn.getresponse()
        body = response.read()
        conn.close()
        return response.status, json.loads(body) if response.status < 300 else None

    def test_disconnect(self):
        prompt = "قائمة خبز، حليب"
        self.assertEqual(self.call(prompt)[0], 202)
        self.assertEqual(self.call(prompt)[0], 202)
        self.assertEqual(self.call("other")[0], 409)
        agent.init()
        self.assertTrue(agent.process())
        self.assertFalse(agent.process())
        self.assertEqual(self.call(), (200, dict(prompt=prompt, result="☐ خبز\n☐ حليب")))

    def test_rejections(self):
        self.assertEqual(self.call("secret", "wrong")[0], 401)
        self.assertEqual(self.call(" ")[0], 400)
        self.assertEqual(self.call("a"*8193)[0], 413)
        self.assertEqual(self.call()[0], 404)

    def test_no_paid_fallback(self):
        with patch.dict(agent.os.environ, {}, clear=True):
            self.assertIn("غير متصل", agent.answer("hello"))
