"""Actual edge probe -> Nginx TLS -> read-only API, synthetic datastore boundary.

Runs only in disposable CI. The real HTTP and TLS stack and nonce/scope
checks are exercised. The default mode mocks datastores; the explicit
connected mode uses only the fixed disposable PostgreSQL and Redis fixtures.
"""
from contextlib import ExitStack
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
        self.rehearse(connected=False)

    @unittest.skipUnless(os.environ.get("ARC_HYBRID_CONNECTED_CI") == "1",
                         "Disposable PostgreSQL and Redis TLS fixture required")
    def test_connected_dependency_rehearsal(self):
        self.rehearse(connected=True)

    def rehearse(self, *, connected):
        settings, env = fixture()
        # The PostgreSQL workflow also runs migrations. Explicitly exclude
        # its ambient migration DSN from BOTH rehearsal profiles; the
        # application startup guard remains unchanged.
        settings = settings.model_copy(update={"arc_migration_database_url": None})
        env.update(ARC_HYBRID_REHEARSAL="1",
                   ARC_STAGING_HTTP_ONLY="1", ARC_STAGING_CONNECTOR_READONLY="1",
                   ARC_STAGING_BUSINESS_ID="201", ARC_STAGING_PBX_ID="101")
        calls = []

        async def startup(*args, **kwargs):
            return True

        def authorized(url, config, business, pbx, token):
            calls.append((business, pbx))
            return token == "disposable-ci"

        token = "disposable-ci"
        if connected:
            from pydantic import SecretStr
            from tests.test_arc_staging_connector_postgres import READ_DSN, DB
            # Fixed disposable fixture identity; never consume an ambient DSN.
            if os.environ.get("ARC_CONNECTOR_READONLY_CI") != "1":
                raise RuntimeError("Disposable connector fixture required")
            settings = settings.model_copy(update={
                "arc_database_url": SecretStr(READ_DSN),
                "arc_migration_database_url": None,
                "arc_db_ssl_root_cert": os.environ["ARC_DB_SSL_ROOT_CERT"],
                "arc_redis_ssl_root_cert": os.environ["ARC_REDIS_SSL_ROOT_CERT"],
                **{"arc_" + role + "_redis_url": SecretStr(
                    f"rediss://default:local-ci-only@127.0.0.1:{port}/0")
                   for role, port in (("cache", 16379), ("queue", 16380), ("media", 16381))},
            })
            env.update(ARC_STAGING_EXPECTED_DB_HOST="127.0.0.1",
                       ARC_STAGING_EXPECTED_DB_NAME=DB,
                       ARC_STAGING_EXPECTED_DB_PORT="5432",
                       ARC_STAGING_EXPECTED_CACHE_TARGET="127.0.0.1:16379",
                       ARC_STAGING_EXPECTED_QUEUE_TARGET="127.0.0.1:16380",
                       ARC_STAGING_EXPECTED_MEDIA_TARGET="127.0.0.1:16381")
            token = "fixture-only"

        with ExitStack() as stack:
            tmp = stack.enter_context(tempfile.TemporaryDirectory())
            if not connected:
                stack.enter_context(patch.object(backend, "isolate_startup", startup))
                stack.enter_context(patch.object(backend, "_verify_reader_target"))
                stack.enter_context(patch.object(backend, "_authorized", authorized))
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
                    if host == HOST:
                        return original_resolve("127.0.0.1", *args, **kwargs)
                    if connected and host == "127.0.0.1":
                        return original_resolve(host, *args, **kwargs)
                    raise AssertionError("Unexpected network destination")

                def config(token=token, pbx=101):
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
                    if not connected:
                        self.assertEqual(calls, [(201, 101), (201, 101)])
                    # Actual upstream outage: leave the TLS proxy running,
                    # but stop the private API and ensure no cached success.
                    server.should_exit = True
                    thread.join(timeout=10)
                    self.assertFalse(thread.is_alive())
                    self.assertFalse(app.state.ready)
                    with patch.dict(os.environ, SSL_CERT_FILE=str(tls / "public.crt")):
                        with self.assertRaises(RuntimeError):
                            probe_business_api(config())
                    # Explicit new generation, never resume a failed command.
                    app = backend.create_app(settings, env)
                    server = uvicorn.Server(uvicorn.Config(
                        app, host="127.0.0.1", port=8000, workers=1,
                        access_log=False, proxy_headers=False, log_level="critical"))
                    thread = threading.Thread(target=server.run, daemon=True)
                    thread.start()
                    for _ in range(100):
                        if server.started:
                            break
                        if not thread.is_alive():
                            self.fail("Fresh API failed startup")
                        time.sleep(0.1)
                    else:
                        self.fail("Fresh API unavailable")
                    with patch.dict(os.environ, SSL_CERT_FILE=str(tls / "public.crt")):
                        report = probe_business_api(config())
                        self.assertIs(report["fresh_response_verified"], True)
                        self.assertIs(report["connector_authentication_verified"], True)
                    if not connected:
                        self.assertEqual(calls, [(201, 101), (201, 101), (201, 101)])
                    print("ARC_HYBRID_UPSTREAM_OUTAGE_REHEARSAL_OK fresh_generation=true")
                    if connected:
                        import json
                        import math
                        from statistics import median
                        samples = []
                        with patch.dict(os.environ, SSL_CERT_FILE=str(tls / "public.crt")):
                            for _ in range(20):
                                start = time.perf_counter()
                                result = probe_business_api(config())
                                self.assertIs(result["fresh_response_verified"], True)
                                samples.append((time.perf_counter() - start) * 1000)
                        self.assertTrue(all(math.isfinite(x) and x >= 0 for x in samples))
                        print("ARC_HYBRID_RUNTIME_LATENCY " + json.dumps({
                            "samples": len(samples), "median_ms": round(median(samples), 3),
                            "p95_ms": round(sorted(samples)[18], 3),
                            "max_ms": round(max(samples), 3),
                            "revalidation_enabled": True, "production_ready": False,
                        }, sort_keys=True))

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
            if connected:
                # Fresh ASGI generation: a rejected Redis credential must
                # prevent startup. Do not alter or restart any datastore.
                from fastapi.testclient import TestClient
                from redis.exceptions import AuthenticationError
                bad_settings = settings.model_copy(update={
                    "arc_media_redis_url": SecretStr(
                        "rediss://default:wrong-synthetic-ci@127.0.0.1:16381/0")})
                denied_app = backend.create_app(bad_settings, env)
                with self.assertRaises(AuthenticationError):
                    with TestClient(denied_app):
                        self.fail("Unexpected startup with invalid Redis credential")
                self.assertFalse(denied_app.state.ready)
                # Recovery is a new application generation with the known
                # disposable fixture, not a retry of a failed command.
                recovered_app = backend.create_app(settings, env)
                with TestClient(recovered_app) as client:
                    health = client.get("/__arc/staging")
                    self.assertEqual(health.status_code, 200)
                    self.assertIs(health.json()["ready"], True)
                    self.assertIs(health.json()["business_api_enabled"], False)
                    self.assertIs(health.json()["production_ready"], False)
                self.assertFalse(recovered_app.state.ready)
                print("ARC_HYBRID_STARTUP_FAULT_REHEARSAL_OK fresh_generation=true")
                # Only the dedicated, nonpersistent media container created
                # by this CI job may be stopped. No ambient Docker target.
                import json
                import re
                from redis import Redis
                container = os.environ["ARC_HYBRID_CI_MEDIA_CONTAINER"]
                if (os.environ.get("GITHUB_ACTIONS") != "true"
                        or not re.fullmatch(r"[0-9a-f]{64}", container)):
                    raise RuntimeError("Explicit disposable CI container required")
                inventory = json.loads(subprocess.check_output(
                    ["docker", "inspect", container], timeout=10))[0]
                self.assertEqual(inventory["Id"], container)
                self.assertEqual(inventory["Name"], "/arc-combined-media")
                self.assertEqual(inventory["Config"]["Labels"]["arc.disposable-run"],
                                 os.environ["GITHUB_RUN_ID"] + "-" + os.environ["GITHUB_RUN_ATTEMPT"])
                self.assertEqual(inventory["HostConfig"]["PortBindings"],
                                 {"6379/tcp": [{"HostIp": "127.0.0.1", "HostPort": "16381"}]})
                fault_app = backend.create_app(settings, env)
                with TestClient(fault_app) as client:
                    self.assertEqual(client.get("/__arc/staging").status_code, 200)
                    try:
                        subprocess.run(["docker", "stop", "-t", "5", container],
                                       check=True, capture_output=True, timeout=15)
                        started = time.perf_counter()
                        reply = client.get("/__arc/staging")
                        rejected_ms = (time.perf_counter() - started) * 1000
                        self.assertEqual(reply.status_code, 503)
                        self.assertIs(reply.json()["ready"], False)
                        self.assertFalse(fault_app.state.ready)
                    finally:
                        subprocess.run(["docker", "start", container],
                                       check=True, capture_output=True, timeout=15)
                    with Redis(host="127.0.0.1", port=16381, password="local-ci-only",
                               ssl=True, ssl_cert_reqs="required", ssl_check_hostname=True,
                               ssl_ca_certs=settings.arc_redis_ssl_root_cert,
                               socket_connect_timeout=1, socket_timeout=1) as restored:
                        for _ in range(20):
                            try:
                                if restored.ping():
                                    break
                            except Exception:
                                time.sleep(0.5)
                        else:
                            self.fail("Disposable media Redis did not recover")
                    self.assertEqual(client.get("/__arc/staging").status_code, 503)
                    reply = client.get("/api/v1/telephony/connector/preflight",
                                       params={"nonce": "a" * 32}, headers={
                                           "Authorization": "Bearer fixture-only",
                                           "X-Hesabix-Business-Id": "201",
                                           "X-Hesabix-Pbx-Id": "101"})
                    self.assertEqual(reply.status_code, 503)
                with TestClient(backend.create_app(settings, env)) as fresh:
                    self.assertEqual(fresh.get("/__arc/staging").status_code, 200)
                print("ARC_HYBRID_REAL_REDIS_OUTAGE_VERIFIED "
                      f"rejection_ms={rejected_ms:.3f} fresh_generation=true production_ready=false")

            print("ARC_HYBRID_CONNECTOR_TLS_REHEARSAL_OK "
                  f"datastore_mocked={str(not connected).lower()} production_ready=false")


if __name__ == "__main__":
    unittest.main()
