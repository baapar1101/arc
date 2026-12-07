"""Actual Nginx loopback TLS rehearsal; uses only disposable certificates."""
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import shutil
import ssl
import subprocess
import tempfile
import threading
import time
import unittest

from render_ingress import render

HOST = "hybrid.example.invalid"
PATH = "/api/v1/telephony/connector/preflight?nonce=" + "a" * 32


class GeneratorTests(unittest.TestCase):
    def test_refuses_unsafe_inputs(self):
        for hostname in ("tamastore.ir", "a.tamastore.ir", "bad;name",
                         "https://hybrid.example.invalid", "UPPER.example.invalid",
                         "arc-api-black.vercel.app"):
            with self.subTest(hostname=hostname), self.assertRaises(ValueError):
                render(hostname, "/tmp/tls", "/tmp/state")
        for directory in ("relative", "/tmp/../bad", "/tmp/bad;value"):
            with self.subTest(directory=directory), self.assertRaises(ValueError):
                render(HOST, directory, "/tmp/state")
        with self.assertRaises(ValueError):
            render(HOST, "/tmp/same", "/tmp/same")

    def test_local_only(self):
        config = render(HOST, "/tmp/tls", "/tmp/state")
        self.assertIn("listen 127.0.0.1:9444 ssl;", config)
        self.assertIn("proxy_pass http://127.0.0.1:8000;", config)
        self.assertIn("proxy_next_upstream off;", config)
        self.assertIn("proxy_pass_request_headers off;", config)


class ProxyTests(unittest.TestCase):
    def test_actual_tls_proxy_contract(self):
        calls = []

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                calls.append((self.path, dict(self.headers)))
                self.send_response(200)
                self.send_header("Set-Cookie", "synthetic=hidden")
                self.end_headers()
                self.wfile.write(b"synthetic-ok")

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tls = root / "tls"
            state = root / "state"
            tls.mkdir()
            (state / "body").mkdir(parents=True)
            (state / "proxy").mkdir()
            subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048",
                            "-nodes", "-days", "1", "-subj", "/CN=" + HOST,
                            "-addext", "subjectAltName=DNS:" + HOST + ",IP:127.0.0.1",
                            "-keyout", str(tls / "public.key"),
                            "-out", str(tls / "public.crt")],
                           check=True, capture_output=True)
            conf = root / "nginx.conf"
            conf.write_text(render(HOST, tls, state))
            nginx = shutil.which("nginx") or "/usr/sbin/nginx"
            command = [nginx, "-p", str(root) + "/", "-c", str(conf)]
            subprocess.run(command + ["-t"], check=True, capture_output=True)
            with ThreadingHTTPServer(("127.0.0.1", 8000), Handler) as upstream:
                thread = threading.Thread(target=upstream.serve_forever, daemon=True)
                thread.start()
                try:
                    process = subprocess.Popen(command + ["-g", "daemon off;"],
                                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    try:
                        context = ssl.create_default_context(cafile=str(tls / "public.crt"))

                        def request(method, path, **headers):
                            conn = http.client.HTTPSConnection("127.0.0.1", 9444, context=context, timeout=2)
                            try:
                                conn.request(method, path, headers={"Host": HOST} | headers)
                                response = conn.getresponse()
                                return response.status, response.read(), dict(response.getheaders())
                            finally:
                                conn.close()

                        for attempt in range(30):
                            if process.poll() is not None:
                                self.fail("Nginx exited before readiness")
                            try:
                                self.assertEqual(request("GET", "/docs")[0], 404)
                                break
                            except OSError:
                                time.sleep(0.1)
                        else:
                            self.fail("Nginx unavailable")
                        for method, path, headers in [
                            ("POST", PATH, {}),
                            ("GET", "/__arc/staging", {}),
                            ("GET", "/api/v1/businesses", {}),
                            ("GET", PATH + "&extra=1", {}),
                            ("GET", PATH + "&nonce=" + "b"*32, {}),
                            ("GET", PATH.replace("/connector/", "/%63onnector/"), {}),
                            ("GET", PATH, {"Host": "other.example.invalid"}),
                            ("GET", PATH, {"Upgrade": "websocket"}),
                        ]:
                            with self.subTest(method=method, path=path, headers=headers):
                                self.assertIn(request(method, path, **headers)[0], (400, 404, 421))
                        self.assertEqual(calls, [])
                        status, body, headers = request("GET", PATH, **{
                            "Authorization": "Bearer disposable-ci",
                            "X-Hesabix-Business-Id": "201", "X-Hesabix-Pbx-Id": "101",
                            "Cookie": "not-forwarded", "X-Forwarded-For": "192.0.2.1"})
                        self.assertEqual((status, body), (200, b"synthetic-ok"))
                        self.assertEqual(len(calls), 1)
                        actual = {k.lower(): v for k, v in calls[0][1].items()}
                        self.assertEqual(calls[0][0], PATH)
                        self.assertEqual(actual["authorization"], "Bearer disposable-ci")
                        self.assertEqual(actual["x-hesabix-business-id"], "201")
                        self.assertEqual(actual["x-hesabix-pbx-id"], "101")
                        self.assertNotIn("cookie", actual)
                        self.assertNotIn("x-forwarded-for", actual)
                        reply_headers = {k.lower(): v for k, v in headers.items()}
                        self.assertNotIn("set-cookie", reply_headers)
                        self.assertEqual(reply_headers["cache-control"], "no-store")
                    finally:
                        process.terminate()
                        try:
                            process.wait(timeout=5)
                        except subprocess.TimeoutExpired:
                            process.kill()
                            process.wait(timeout=5)
                finally:
                    upstream.shutdown()
                    thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()
