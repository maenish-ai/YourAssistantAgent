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

    def call(self, prompt=None, token="t"*40, key="a"*36, history=False, parent=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3)
        conn.request("GET" if prompt is None else "PUT", ("/follow/" + key + "/" + parent if parent else "/jobs/" + key),
                     prompt.encode() if prompt is not None else None, {"Authorization":"Bearer "+token, "X-Recent-Jobs":str(int(history))})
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

    def test_model_isolated(self):
        with patch.dict(agent.os.environ, {"LOCAL_GGUF":"/model", "AGENT_TOKEN":"private"}), \
                patch.object(agent.subprocess, "run") as run:
            run.return_value.stdout = b'{"response":"ok"}'
            self.assertEqual(agent.answer("سلام"), "ok")
            args, kwargs = run.call_args
            self.assertNotIn("AGENT_TOKEN", kwargs["env"])
            self.assertEqual(json.loads(kwargs["input"])["prompt"], "سلام")
            self.assertNotIn("سلام", args[0])
            run.side_effect = agent.subprocess.TimeoutExpired("node", 180)
            self.call("test")
            self.assertTrue(agent.process())
            self.assertIn("تعذّر", self.call()[1]["result"])

    @unittest.skipUnless(agent.os.getenv("LOCAL_GGUF"), "real CPU model not configured")
    def test_real_arabic_reply(self):
        prompt = "ما هي عاصمة فرنسا؟ أجب بالعربية فقط"
        self.assertEqual(self.call(prompt)[0], 202)
        self.assertTrue(agent.process())
        response = self.call()
        self.assertIn("باريس", response[1]["result"])
        self.assertEqual(response, self.call(prompt))
        self.assertFalse(agent.process())

    def test_incomplete_tls_config_fails_closed(self):
        for name in ("AGENT_CERT", "AGENT_KEY"):
            with patch.dict(agent.os.environ, {name: "path"}, clear=True):
                with self.assertRaises(ValueError):
                    agent.create_server(0)

    def test_cross_device_latest(self):
        self.assertEqual(self.call(key="latest")[0], 404)
        self.assertEqual(self.call("bad", key="latest")[0], 404)
        self.call("قائمة خبز")
        self.assertEqual(self.call(key="latest", token="wrong")[0], 401)
        code, first = self.call(key="latest")
        self.assertEqual(code, 202)
        self.assertEqual(first["id"], "a"*36)
        self.call("قائمة حليب", key="b"*36)
        self.assertTrue(agent.process())
        self.assertTrue(agent.process())
        self.assertEqual(self.call(key=first["id"])[1]["result"], "☐ خبز")
        self.assertEqual(self.call(key="latest")[1]["result"], "☐ حليب")

    def test_history_is_authenticated_bounded_and_anchored(self):
        for i in range(12):
            self.call("قائمة " + str(i), key=f"{i:036x}")
        self.assertNotIn("history", self.call(key="latest")[1])
        self.assertEqual(self.call(key="latest", token="wrong", history=True)[0], 401)
        prior = self.call(key="latest", history=True)[1]["history"]
        self.assertEqual([x["prompt"] for x in prior], ["قائمة "+str(i) for i in range(2,11)])
        self.assertIsNone(prior[-1]["result"])
        self.assertTrue(agent.process())
        anchored = self.call(key=f"{1:036x}", history=True)[1]
        self.assertEqual(anchored["history"], [{"prompt":"قائمة 0","result":"☐ 0","id":"0"*36}])

    def test_follow_uses_selected_branch_only(self):
        a,b,c = ("a"*36, "b"*36, "c"*36)
        self.call("قائمة تفاح")
        self.assertEqual(self.call("ماذا؟", key=c, parent=a)[0], 409)
        agent.process()
        self.call("قائمة سر", key=b)
        agent.process()
        self.assertEqual(self.call("ماذا؟", key=c, parent=a)[0], 202)
        self.assertEqual(self.call("ماذا؟", key=c, parent=b)[0], 409)
        self.assertEqual(self.call("ماذا؟", key=c)[0], 409)
        agent.init()
        with patch.object(agent, "answer", return_value="تفاح") as model:
            agent.process()
            model.assert_called_once_with("ماذا؟", [{"prompt":"قائمة تفاح","result":"☐ تفاح"}])
        self.assertEqual(self.call("ماذا؟", key=c, parent=a)[0], 200)
        self.assertFalse(agent.process())

    @unittest.skipUnless(agent.os.getenv("LOCAL_GGUF"), "real model")
    def test_real_follow(self):
        self.call("قائمة برتقال")
        agent.process()
        self.call("ما الفاكهة المذكورة في القائمة السابقة؟", key="b"*36, parent="a"*36)
        agent.process()
        self.assertIn("برتقال", self.call(key="b"*36)[1]["result"])
