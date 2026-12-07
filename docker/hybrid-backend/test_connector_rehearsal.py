"""Actual edge probe -> Nginx TLS -> read-only API, synthetic datastore boundary.

Runs only in disposable CI. The real HTTP and TLS stack and nonce/scope
checks are exercised; PostgreSQL and Redis authorization are mocked.
"""
import os
from pathlib import Path
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import uvicorn
import arc_staging_connector_readonly as backend
from app.services.telephony.gateway_edge_preflight import probe_business_api
from tests.test_arc_staging_api_preflight import fixture
from render_ingress import render

HOST = "hybrid.example.invalid"


class IntegratedRehearsalTests(unittest.TestCase):
    def test_edge_probe_over_real_tls_to_actual_readonly_routes(self):
        settings, env = fixture()
        env.update(ARC_STAGING_HTTP_ONLY="1", ARC_STAGING_CONNECTOR_READONLY="1",
                   ARC_STAGING_BUSINESS_ID="201", ARC_STAGING_PBX_ID="101")
        calls = []

        async def startup(*args, **kwargs):
            return True

        def authorized(url, config, business, pbx, token):
            calls.append((business, pbx))
            return token == "disposable-ci"

        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(backend, "isolate_startup", startup), \
                patch.object(backend, "_verify_reader_target"), \
                patch.object(backend, "_authorized", authorized):
            root = Path(tmp)
            tls = root / "tls"
            state = root / "state"
            tls.mkdir()
            (state / "body").mkdir(parents=True)
            (state / "proxy").mkdir()
            subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048",
                            "-nodes", "-days", "1", "-subj", "/CN=" + HOST,
                            "-addext", "subjectAltName=DNS:" + HOST,
                            "-keyout", str(tls / "public.key"),
                            "-out", str(tls / "public.crt")],
                           check=True, capture_output=True)
            conf = root / "nginx.conf"
            conf.write_text(render(HOST, tls, state))
            command = [shutil.which("nginx") or "/usr/sbin/nginx", "-p",
                       str(root) + "/", "-c", str(conf)]
            subprocess.run(command + ["-t"], check=True, capture_output=True)
            app = backend.create_app(settings, env)
            server = uvicorn.Server(uvicorn.Config(
                app, host="127.0.0.1", port=8000, workers=1,
                access_log=False, proxy_headers=False, log_level="critical"))
            thread = threading.Thread(target=server.run, daemon=True)
            thread.start()
            proxy = None
            try:
                for _ in range(50):
                    if server.started:
                        break
                    if not thread.is_alive():
                        self.fail("Read-only API failed startup")
                    time.sleep(0.1)
                else:
                    self.fail("Read-only API unavailable")
                proxy = subprocess.Popen(command + ["-g", "daemon off;"],
                                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                for _ in range(50):
                    if proxy.poll() is not None:
                        self.fail("Proxy failed startup")
                    try:
                        with socket.create_connection(("127.0.0.1", 9444), timeout=0.2):
                            break
                    except OSError:
                        time.sleep(0.1)
                else:
                    self.fail("Proxy unavailable")
                original_resolve = socket.getaddrinfo

                def resolve(host, *args, **kwargs):
                    if host != HOST:
                        raise AssertionError("Unexpected network destination")
                    return original_resolve("127.0.0.1", *args, **kwargs)

                def config(token="disposable-ci", pbx=101):
                    return SimpleNamespace(
                        business_id=201, pbx_id=pbx,
                        child_env={"HESABIX_API_URL": "https://" + HOST + ":9444",
                                   "HESABIX_CONNECTOR_TOKEN": token})

                with patch("socket.getaddrinfo", side_effect=resolve):
                    # No trust bypass: the untrusted disposable cert must fail.
                    with self.assertRaises(ssl.SSLCertVerificationError):
                        probe_business_api(config())
                    self.assertEqual(calls, [])
                    # Trust only this test's certificate through the normal CA
                    # environment; hostname and nonce verification stay enabled.
                    with patch.dict(os.environ, SSL_CERT_FILE=str(tls / "public.crt")):
                        self.assertEqual(probe_business_api(config()), {
                            "https_verified": True,
                            "connector_authentication_verified": True,
                            "scope_verified": True, "fresh_response_verified": True})
                        with self.assertRaises(RuntimeError):
                            probe_business_api(config(token="wrong-synthetic"))
                        with self.assertRaises(RuntimeError):
                            probe_business_api(config(pbx=102))
                    self.assertEqual(calls, [(201, 101), (201, 101)])
                self.assertNotIn("app.main", sys.modules)
            finally:
                if proxy is not None:
                    proxy.terminate()
                    try:
                        proxy.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        proxy.kill()
                        proxy.wait(timeout=5)
                server.should_exit = True
                thread.join(timeout=10)
                self.assertFalse(thread.is_alive())
            print("ARC_HYBRID_CONNECTOR_TLS_REHEARSAL_OK datastore_mocked=true production_ready=false")


if __name__ == "__main__":
    unittest.main()
