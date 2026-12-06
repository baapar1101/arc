"""Actual TLS and least-privilege SQL rehearsal with disposable synthetic data."""
import os
from hashlib import sha256

import psycopg2
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

import arc_staging_connector_readonly as entry
from app.core.managed_database import managed_postgres_url
from tests.test_arc_staging_connector_readonly import config

pytestmark = pytest.mark.skipif(
    os.getenv("ARC_CONNECTOR_READONLY_CI") != "1",
    reason="dedicated disposable TLS connector fixture only",
)

DB = "arc_connector_rehearsal"
READ_DSN = "postgresql://arc_connector_reader:local-ci-reader-only@127.0.0.1:5432/" + DB
ADMIN_DSN = "postgresql://rehearsal:local-ci-only@127.0.0.1:5432/" + DB
PATH = "/api/v1/telephony/connector/preflight"
NONCE = "a" * 32


def test_real_tls_scoped_auth_revocation_and_readonly_role(monkeypatch):
    settings, env = config()
    ca = os.environ["ARC_DB_SSL_ROOT_CERT"]
    settings = settings.model_copy(update={
        "arc_database_url": SecretStr(READ_DSN),
        "arc_db_ssl_root_cert": ca,
        "arc_migration_database_url": None,
    })
    env.update(ARC_STAGING_EXPECTED_DB_HOST="127.0.0.1",
               ARC_STAGING_EXPECTED_DB_NAME=DB,
               ARC_STAGING_EXPECTED_DB_PORT="5432")
    read_url = managed_postgres_url(READ_DSN, root_cert=ca)
    admin_url = managed_postgres_url(ADMIN_DSN, root_cert=ca)
    assert read_url.host == admin_url.host == "127.0.0.1"
    assert read_url.database == admin_url.database == DB
    assert read_url.username == "arc_connector_reader"
    reader = entry.connect_listener(read_url)
    try:
        with reader.cursor() as cur:
            cur.execute("SELECT current_user,current_database()")
            assert cur.fetchone() == ("arc_connector_reader", DB)
            cur.execute("SELECT has_table_privilege(current_user,'public.telephony_pbx_connections','UPDATE')")
            assert cur.fetchone() == (False,)
            with pytest.raises(psycopg2.errors.InsufficientPrivilege):
                cur.execute("UPDATE public.telephony_pbx_connections SET is_active=false WHERE id=101")
    finally:
        reader.close()

    # Only the already-tested Redis/startup gate is substituted here. The
    # request handler, TLS, revision and SQL authorization are NOT mocked.
    async def startup(*args, **kwargs):
        return True
    monkeypatch.setattr(entry, "isolate_startup", startup)
    admin = entry.connect_listener(admin_url)
    headers = {"Authorization": "Bearer fixture-only",
               "X-Hesabix-Business-Id": "201", "X-Hesabix-Pbx-Id": "101"}
    def request(client, token="fixture-only", **changes):
        return client.get(PATH, params={"nonce": NONCE},
                          headers={**headers, "Authorization": "Bearer " + token, **changes})
    try:
        with TestClient(entry.create_app(settings, env)) as client, admin.cursor() as cur:
            reply = request(client)
            assert reply.status_code == 200
            assert reply.json()["data"]["nonce"] == NONCE
            assert reply.headers["cache-control"] == "no-store"
            assert request(client, "incorrect").status_code == 401
            assert request(client, **{"X-Hesabix-Business-Id": "202",
                                      "X-Hesabix-Pbx-Id": "102"}).status_code == 401
            cur.execute("UPDATE public.telephony_pbx_connections SET is_active=false WHERE id=101")
            assert request(client).status_code == 401
            cur.execute("UPDATE public.telephony_pbx_connections SET is_active=true WHERE id=101")
            cur.execute("UPDATE public.businesses SET deleted_at=now() WHERE id=201")
            assert request(client).status_code == 401
            cur.execute("UPDATE public.businesses SET deleted_at=NULL WHERE id=201")
            digest = sha256(b"synthetic-pepper:rotated-fixture").hexdigest()
            cur.execute("UPDATE public.telephony_pbx_connections SET connector_token_hash=%s WHERE id=101",
                        (digest,))
            assert request(client).status_code == 401
            assert request(client, "rotated-fixture").status_code == 200
            cur.execute("UPDATE public.alembic_version SET version_num='wrong_revision'")
            assert request(client, "rotated-fixture").status_code == 503
    finally:
        admin.close()
