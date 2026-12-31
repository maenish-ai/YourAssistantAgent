import contextlib
import hashlib
import http.client
import io
import os
import ssl
import threading
import time
import unittest
from unittest.mock import Mock, patch

import pairing_window
import receive_once


class PairingDisplay(unittest.TestCase):
    def test_qr_roundtrip_authorizes_only_its_session(self):
        try:
            import segno
            import zxingcpp
            from PIL import Image
        except ImportError:
            self.skipTest("QR test dependencies missing")
        with receive_once.create("127.0.0.1",0,None,None,({"id":"sample"},{})) as server:
            with Image.open(io.BytesIO(pairing_window.encode(server.pairing))) as image:
                result = zxingcpp.read_barcode(image)
            self.assertIsNotNone(result)
            self.assertTrue(result.text == server.pairing)
            version, pin, token = result.text.split(".")
            self.assertEqual(version,"m1")
            threading.Thread(target=server.serve_forever,daemon=True).start()
            try:
                # The private test endpoint has a self-signed leaf. Check the
                # scanned pin on this exact connection before sending any secret.
                ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
                ctx.check_hostname = False
                ctx.verify_mode = ssl.CERT_NONE
                for secret,status in [(token,200),(token+"x",401)]:
                    client = http.client.HTTPSConnection(*server.server_address, context=ctx, timeout=5)
                    try:
                        client.connect()
                        self.assertEqual(hashlib.sha256(client.sock.getpeercert(True)).hexdigest(),pin)
                        client.request("GET","/jobs/latest",headers={"Authorization":"Bearer "+secret})
                        reply=client.getresponse()
                        self.assertEqual(reply.status,status)
                        reply.read()
                    finally:
                        client.close()
            finally:
                server.shutdown()

    def test_no_terminal_fallback_or_worker_on_window_failure(self):
        server = Mock(pairing="private")
        start = Mock()
        output = io.StringIO()
        with patch.object(pairing_window,"Window",side_effect=RuntimeError("private")), \
                contextlib.redirect_stdout(output), self.assertRaises(SystemExit) as failure:
            pairing_window.serve(server, True, start)
        self.assertNotIn("private",output.getvalue()+str(failure.exception))
        start.assert_not_called()
        server.handle_request.assert_not_called()

    def test_expiry_closes_only_display(self):
        window = pairing_window.Window.__new__(pairing_window.Window)
        root = window.root = Mock()
        window.until = time.monotonic()-1
        window.tick()
        root.destroy.assert_called_once()
        server = Mock(pairing="private",deadline=time.monotonic()+10)
        server.handle_request.side_effect=KeyboardInterrupt
        with patch.object(pairing_window,"Window",return_value=window), contextlib.redirect_stdout(io.StringIO()) as out:
            pairing_window.serve(server,True)
        self.assertNotIn("private",out.getvalue())
        server.handle_request.assert_called_once()
        self.assertIsNone(window.root)

    @unittest.skipUnless(os.getenv("MAENISH_QR_SMOKE")=="1","Requires desktop")
    def test_desktop(self):
        server = Mock(pairing="m1."+"a"*64+"."+"b"*43,server_address=("127.0.0.1",8787),
                      deadline=time.monotonic()+600)
        window = pairing_window.Window(server)
        self.addCleanup(window.close)
        window.tick()
        self.assertGreater(window.photo.width(),200)
        self.assertLessEqual(window.until-time.monotonic(),90)
        window.until=0
        window.tick()
        self.assertIsNone(window.root)
