import http.client
import json
from pathlib import Path
import shutil
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

try:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
except ImportError:
    Ed25519PrivateKey = None

from tool import fx_mcp, fx_server
from tool.fx_license import License, LicenseError, PUBLIC_KEY_FILE, PRODUCT, encode


@unittest.skipIf(Ed25519PrivateKey is None, "Install cryptography to test the commercial edition")
class CommercialActivation(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.app = root / "app"
        self.editor = self.app / "editor"
        self.editor.mkdir(parents=True)
        self.license = License(self.app, root / "licenses")
        self.secret = Ed25519PrivateKey.generate()
        (self.app / PUBLIC_KEY_FILE).write_bytes(self.secret.public_key().public_bytes_raw())

    def code(self, *, secret=None, expires=None):
        claims = {"product": PRODUCT, "id": "1" * 32, "expires": expires}
        body = json.dumps(claims).encode()
        return f"DKFX1.{encode(body)}.{encode((secret or self.secret).sign(body))}"

    def test_expired_wrong_and_altered_keys_leave_valid_activation_in_place(self):
        self.assertFalse(self.license.status()["active"])
        valid = self.code()
        self.license.activate(valid)
        for invalid in (self.code(expires=int(time.time()) - 1), self.code(secret=Ed25519PrivateKey.generate()),
                        valid[:-2], "DKFX1.invalid.invalid"):
            with self.assertRaises(LicenseError):
                self.license.activate(invalid)
            self.assertTrue(self.license.status()["active"])

    def test_editor_and_mcp_share_activation(self):
        (self.editor / "index.html").write_text("The editor", encoding="utf-8")
        shutil.copyfile(fx_server.LIBRARY / "editor/license.html", self.editor / "license.html")
        server = self.enterContext(fx_server.create_server(library=self.app, port=0))
        server.license = self.license
        worker = threading.Thread(target=server.serve_forever)
        worker.start()
        self.addCleanup(worker.join)
        self.addCleanup(server.shutdown)

        def request(method, path, body=None):
            with self.subTest(method=method, path=path):
                conn = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
                try:
                    conn.request(method, path, body=body, headers={"Content-Type": "application/json"})
                    response = conn.getresponse()
                    return response.status, response.read()
                finally:
                    conn.close()

        invoke = {"method": "tools/call", "params": {"name": "list_blocks"}, "id": 8}
        with patch.object(fx_mcp, "License", return_value=self.license):
            self.assertIn(b"DKFX1", request("GET", "/")[1])
            self.assertEqual(request("GET", "/api/schema")[0], 403)
            self.assertTrue(json.loads(request("GET", "/api/status")[1])["license"]["required"])
            self.assertTrue(fx_mcp.handle(invoke)["result"]["isError"])
            self.assertEqual(request("POST", "/api/license", '{"key":"bad"}')[0], 400)
            self.assertEqual(request("POST", "/api/license", json.dumps({"key": self.code()}))[0], 200)
            self.assertEqual(request("GET", "/"), (200, b"The editor"))
            self.assertEqual(request("GET", "/api/schema")[0], 200)
            self.assertFalse(fx_mcp.handle(invoke)["result"]["isError"])
