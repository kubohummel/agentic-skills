"""Exercise the helper against a local HTTPS server; no cluster or credentials needed."""

from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, HTTPServer
import io
import json
from pathlib import Path
import ssl
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import query_metrics


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.received = (self.path, self.headers.get("Authorization"))
        status, body = self.server.reply
        self.send_response(status)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class TestQuery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with TemporaryDirectory() as tmp:
            cert, key = Path(tmp) / "cert.pem", Path(tmp) / "key.pem"
            subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                            "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost",
                            "-keyout", key, "-out", cert], check=True, capture_output=True)
            cls.ca = cert.read_text()
            tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            tls.load_cert_chain(cert, key)
        cls.server = HTTPServer(("127.0.0.1", 0), Handler)
        cls.server.socket = tls.wrap_socket(cls.server.socket, server_side=True)
        thread = Thread(target=cls.server.serve_forever, daemon=True)
        thread.start()
        cls.addClassCleanup(cls.server.server_close)
        cls.addClassCleanup(thread.join)
        cls.addClassCleanup(cls.server.shutdown)

    def invoke(self, status, payload, *, ca=None, host="localhost"):
        self.server.reply = (status, json.dumps(payload).encode())
        self.server.received = None
        values = [f"{host}:{self.server.server_port}", self.ca if ca is None else ca, "test-token"]
        expr = 'ALERTS{alertname="A+B",alertstate="firing"}'
        out = io.StringIO()
        with patch.object(query_metrics, "oc", side_effect=values), redirect_stdout(out), \
                patch.object(sys, "argv", ["query_metrics.py", expr, "--time", "123"]):
            code = query_metrics.main()
        self.assertNotIn("test-token", out.getvalue())
        if self.server.received:
            path, auth = self.server.received
            self.assertEqual(auth, "Bearer test-token")
            self.assertEqual(urlsplit(path).path, "/api/v1/query")
            self.assertEqual(parse_qs(urlsplit(path).query), {"query": [expr], "time": ["123"]})
        return code, json.loads(out.getvalue())

    def test_query_results(self):
        for result, outcome in [([{"metric": {"alertname": "A+B"}, "value": [123, "1"]}], "data"), ([], "empty")]:
            with self.subTest(outcome=outcome):
                code, answer = self.invoke(200, {"status": "success", "data": {"resultType": "vector", "result": result}})
                self.assertEqual((code, answer), (0, {"outcome": outcome, "result": result}))

    def test_errors_are_not_empty_results(self):
        for status, body in [(401, {}), (403, {}), (302, {}), (200, {"status": "error"}),
                             (200, {"status": "success", "data": {}}),
                             (200, {"status": "success", "data": {"result": []}, "warnings": ["store unavailable"]})]:
            with self.subTest(status=status, body=body):
                code, answer = self.invoke(status, body)
                self.assertNotEqual(code, 0)
                self.assertEqual(answer["outcome"], "error")
                if status != 200:
                    self.assertIn(str(status), answer["reason"])

    def test_rejects_untrusted_ca_and_wrong_hostname_before_sending_token(self):
        for options in [{"ca": ""}, {"host": "127.0.0.1"}]:
            with self.subTest(options=options):
                code, answer = self.invoke(200, {}, **options)
                self.assertNotEqual(code, 0)
                self.assertEqual(answer["outcome"], "error")
                self.assertIn("CERTIFICATE_VERIFY_FAILED", answer["reason"])
                self.assertIsNone(self.server.received)
