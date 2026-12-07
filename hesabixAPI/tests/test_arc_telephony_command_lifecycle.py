"""Real PostgreSQL command dispatch and request identity regression tests.

No live PBX, connector or customer data. Run only in the disposable TLS rehearsal.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from threading import Barrier
from types import SimpleNamespace
import os
import uuid

import pytest
import sqlalchemy as sa
from sqlalchemy.orm import sessionmaker

from adapters.db.models.telephony import TelephonyCommand
from app.core.responses import ApiError
from app.core.settings import get_settings
from app.services.telephony.command_identity import reserve_command_identity
from app.services.telephony.telephony_service import ack_command, poll_commands

pytestmark = pytest.mark.skipif(os.getenv("ARC_TELEPHONY_COMMAND_CI") != "1",
                                reason="disposable TLS PostgreSQL only")


@pytest.fixture
def store():
    url = sa.engine.make_url(get_settings().postgresql_dsn)
    assert url.host == "127.0.0.1" and url.database == "rehearsal"
    schema = "arc_tel_ci_" + uuid.uuid4().hex
    engine = sa.create_engine(url)
    factory = sessionmaker(bind=engine.execution_options(
        schema_translate_map={None: schema}), expire_on_commit=False)
    with engine.begin() as conn:
        conn.execute(sa.text(f"CREATE SCHEMA {schema}"))
        for table in ("telephony_commands", "telephony_calls", "telephony_softphone_sessions", "telephony_pbx_connections", "api_keys", "business_permissions", "users", "businesses", "telephony_extensions", "telephony_user_extensions", "telephony_team_supervisors"):
            conn.execute(sa.text(f"CREATE TABLE {schema}.{table} (LIKE public.{table} INCLUDING ALL)"))
    pbx = SimpleNamespace(id=101, business_id=201)
    def command(i, *, business=201, pbx_id=101, status="pending", expires=60, payload=None):
        return TelephonyCommand(id=i, business_id=business, pbx_id=pbx_id,
                                command_id=f"ci-{i}", command_type="hangup",
                                payload=payload or {"type": "hangup"}, status=status,
                                created_by_user_id=1, call_id=301,
                                created_at=datetime.utcnow(),
                                expires_at=datetime.utcnow() + timedelta(seconds=expires))
    try:
        yield SimpleNamespace(factory=factory, pbx=pbx, command=command, engine=engine, schema=schema)
    finally:
        with engine.begin() as conn:
            conn.execute(sa.text(f"DROP SCHEMA {schema} CASCADE"))
        engine.dispose()


def test_concurrent_poll_dispatches_each_command_once(store):
    with store.factory.begin() as db:
        db.add_all([store.command(1, payload={"command_id": "spoof", "type": "spoof", "call_id": 999}),
                    store.command(2), store.command(3, business=202),
                    store.command(4, pbx_id=102), store.command(5, expires=-1)])
    barrier = Barrier(2)
    def run():
        with store.factory() as db:
            barrier.wait(timeout=10)
            return poll_commands(db, store.pbx)
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(run) for _ in range(2)]
        rows = [row for f in futures for row in f.result(timeout=15)]
    assert sorted(row["command_id"] for row in rows) == ["ci-1", "ci-2"]
    assert all(row["type"] == "hangup" and row["call_id"] == 301 for row in rows)
    with store.factory() as db:
        assert not poll_commands(db, store.pbx)
        assert db.get(TelephonyCommand, 1).status == "sent"
        assert db.get(TelephonyCommand, 3).status == "pending"
        assert db.get(TelephonyCommand, 5).status == "pending"


def test_incomplete_edge_envelopes_do_not_fall_back_to_legacy(store):
    with store.factory.begin() as db:
        legacy=store.command(1,payload={"type":"softphone_dtmf","digit":"5",
            "channel":"PJSIP/ci-legacy"})
        legacy.command_type="softphone_dtmf"
        partial=store.command(2,payload={"type":"softphone_dtmf","digit":"6",
            "channel":"PJSIP/ci-edge","edge_fence":"synthetic-incomplete"})
        partial.command_type="softphone_dtmf"
        hangup=store.command(3,payload={"type":"softphone_edge_hangup"})
        hangup.command_type="softphone_edge_hangup"
        db.add_all([legacy,partial,hangup])
    barrier=Barrier(2)
    def poll():
        with store.factory() as db:
            barrier.wait(timeout=10)
            return poll_commands(db,store.pbx)
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures=[pool.submit(poll) for _ in range(2)]
        dispatched=[row for future in futures for row in future.result(timeout=15)]
    assert dispatched==[{"type":"softphone_dtmf","digit":"5",
        "channel":"PJSIP/ci-legacy","command_id":"ci-1","call_id":301}]
    with store.factory() as db:
        assert db.get(TelephonyCommand,1).status=="sent"
        for row_id in (2,3):
            row=db.get(TelephonyCommand,row_id)
            assert row.status=="failed"
            assert row.result_payload=={"accepted":False,
                "dispatch_state":"edge_authorization_denied"}
        assert not poll_commands(db,store.pbx)


def test_ack_is_scoped_and_first_terminal_result_wins(store):
    with store.factory.begin() as db:
        db.add_all([store.command(1), store.command(2, status="sent", business=202)])
    with store.factory() as db:
        with pytest.raises(ApiError):
            ack_command(db, store.pbx, "ci-1", {"accepted": True})
        with pytest.raises(ApiError):
            ack_command(db, store.pbx, "ci-2", {"accepted": True})
        assert poll_commands(db, store.pbx)[0]["command_id"] == "ci-1"
        with pytest.raises(ApiError):
            ack_command(db, store.pbx, "ci-1", {"accepted": "false"})
        assert ack_command(db, store.pbx, "ci-1", {"accepted": False, "result": "first"})["status"] == "failed"
        original = db.get(TelephonyCommand, 1).acked_at
        assert ack_command(db, store.pbx, "ci-1", {"accepted": True, "result": "second"})["status"] == "failed"
        db.expire_all()
        row = db.get(TelephonyCommand, 1)
        assert row.result_payload == {"accepted": False, "result": "first"}
        assert row.acked_at == original


def test_request_uuid_is_idempotent_and_intent_bound(store):
    args = dict(business_id=201, pbx_id=101, user_id=1, request_id=str(uuid.uuid4()),
                command_type="softphone_dtmf", call_id=301,
                intent={"digit": "5", "session_id": None})
    with store.factory.begin() as db:
        command_id, existing = reserve_command_identity(db, **args)
        assert existing is None
        row = store.command(1, payload=args["intent"])
        row.command_id = command_id
        row.command_type = args["command_type"]
        db.add(row)
    with store.factory() as db:
        replay, existing = reserve_command_identity(db, **args)
        assert replay == command_id and existing.id == 1
        db.commit()
        with pytest.raises(ApiError) as exc:
            reserve_command_identity(db, **{**args, "intent": {"digit": "6", "session_id": None}})
        assert exc.value.error_code == "COMMAND_REQUEST_CONFLICT"
        db.rollback()
        other, existing = reserve_command_identity(db, **{**args, "user_id": 2})
        assert other != command_id and existing is None
        db.rollback()
        with pytest.raises(ApiError):
            reserve_command_identity(db, **{**args, "request_id": "invalid"})
        x, _ = reserve_command_identity(db, **{**args, "request_id": None})
        y, _ = reserve_command_identity(db, **{**args, "request_id": None})
        assert x != y


@pytest.mark.parametrize("status,reason,expired,ended,expected,confirmed", [
    ("pending",None,False,False,"pending",False),
    ("pending",None,True,False,"expired",False),
    ("sent",None,True,False,"delivery_uncertain",False),
    ("sent",None,False,False,"sent",False),
    ("acked","submitted_to_ami",False,False,"acked",False),
    ("acked","ami_confirmed",False,False,"acked",True),
    ("acked","ami_confirmed",False,True,"acked",True),
    ("failed","ami_rejected",False,False,"failed",False),
])
def test_hangup_observations_do_not_claim_pbx_termination(status, reason, expired, ended, expected, confirmed):
    from app.services.telephony.command_status import describe_hangup
    now = datetime.utcnow()
    command = SimpleNamespace(command_id="ci-1", status=status,
        expires_at=now + timedelta(seconds=-1 if expired else 10),
        result_payload={"dispatch_state":reason})
    call = SimpleNamespace(id=301, status="completed" if ended else "answered",
                           ended_at=now if ended else None)
    result = describe_hangup(command, call, now=now)
    assert result["dispatch_status"] == expected
    assert result["ami_confirmed"] is confirmed
    assert result["call_end_recorded"] is ended
    assert result["pbx_termination_verified"] is False
    assert command.status == status


def test_read_hangup_status_requires_command_creator_call_and_pbx_scope(store, monkeypatch):
    from app.services.telephony import command_status
    now = datetime.utcnow()
    call = SimpleNamespace(id=301, pbx_id=101, ended_at=None, status="answered")
    monkeypatch.setattr(command_status, "require_call_in_scope", lambda *args: call)
    ctx = SimpleNamespace(get_user_id=lambda: 1)
    with store.factory.begin() as db:
        row = store.command(1, status="acked")
        row.result_payload = {"dispatch_state":"ami_confirmed","secret":"not exposed"}
        db.add_all([row,store.command(2,business=202),store.command(3,pbx_id=102)])
        foreign = store.command(4)
        foreign.created_by_user_id = 2
        db.add(foreign)
    with store.factory() as db:
        result = command_status.read_hangup_status(db,ctx,201,301,"ci-1")
        assert result["ami_confirmed"] is True
        assert result["pbx_termination_verified"] is False
        assert "secret" not in result
        for cid in ("ci-2","ci-3","ci-4","missing"):
            with pytest.raises(ApiError):
                command_status.read_hangup_status(db,ctx,201,301,cid)


def test_gateway_issuer_requires_current_scoped_binding(store, monkeypatch):
    from dataclasses import replace
    from adapters.db.models.telephony import TelephonyCall, TelephonyPbxConnection, TelephonySoftphoneSession
    from adapters.db.models.user import User
    from app.core.security import hash_api_key
    from app.services.telephony import gateway_authorization as auth
    from app.services.telephony.gateway_grants import BridgeFence

    fence = BridgeFence(201,101,str(uuid.uuid4()),301,1,str(uuid.uuid4()))
    now = datetime.utcnow()
    with store.factory.begin() as db:
        db.add_all([
            TelephonyPbxConnection(id=101,business_id=201,name="synthetic",
                connector_token_hash=hash_api_key("ci-connector"),is_active=True),
            TelephonyCall(id=301,business_id=201,pbx_id=101,asterisk_uniqueid="ci-call",
                direction="outbound",status="answered",assigned_user_id=1),
            TelephonySoftphoneSession(id=1,session_id=fence.session_id,business_id=201,
                pbx_id=101,user_id=1,extension="100",mode="relay",state="in_call",
                call_id=301,media_ticket_hash=hash_api_key("ci-ticket"),
                expires_at=now+timedelta(minutes=2)),
        ])
    monkeypatch.setattr(auth,"is_business_member",lambda db,business,user: (business,user)==(201,1))
    monkeypatch.setattr(auth,"check_telephony_plugin_active",lambda db,business: business==201)
    monkeypatch.setattr(auth.telephony_service,"check_telephony_plugin_active",lambda db,business: business==201)
    monkeypatch.setattr(auth,"has_telephony_perm",lambda ctx,db,business,action: action=="softphone")
    monkeypatch.setattr(auth,"require_call_in_scope",lambda db,ctx,business,call: None)
    ctx = SimpleNamespace(get_user_id=lambda:1)
    with store.factory() as db:
        original_get = db.get
        def get(model,identity,**kwargs):
            if model is User:
                return SimpleNamespace(is_active=identity==1)
            return original_get(model,identity,**kwargs)
        monkeypatch.setattr(db,"get",get)
        assert auth.require_client_issuer(db,ctx,fence,media_ticket="ci-ticket")=="client"
        assert auth.require_connector_issuer(db,fence,connector_token="ci-connector")=="tunnel"
        from app.services.telephony.gateway_lifecycle import BridgeObservation
        observation = BridgeObservation(fence.business_id,fence.pbx_id,fence.session_id,
            fence.call_id,fence.user_id,str(uuid.uuid4()),str(uuid.uuid4()))
        assert auth.validate_lifecycle_binding(db,ctx,observation,fence)
        assert not auth.validate_lifecycle_binding(db,ctx,replace(observation,call_id=302),fence)

        for wrong in (replace(fence,business_id=202),replace(fence,pbx_id=102),
                      replace(fence,user_id=2),replace(fence,call_id=302),
                      replace(fence,session_id=str(uuid.uuid4()))):
            with pytest.raises(ApiError):
                auth.require_live_call_binding(db,wrong)
        with pytest.raises(ApiError):
            auth.require_client_issuer(db,ctx,fence,media_ticket="wrong")
        with pytest.raises(ApiError):
            auth.require_connector_issuer(db,fence,connector_token="wrong")
        with pytest.raises(ApiError):
            auth.require_client_issuer(db,SimpleNamespace(get_user_id=lambda:2),
                                       fence,media_ticket="ci-ticket")
        monkeypatch.setattr(auth,"has_telephony_perm",lambda *args:False)
        assert not auth.validate_lifecycle_binding(db,ctx,observation,fence)
        with pytest.raises(ApiError):
            auth.require_client_issuer(db,ctx,fence,media_ticket="ci-ticket")
        monkeypatch.setattr(auth,"has_telephony_perm",lambda *args:True)
        call = db.get(TelephonyCall,301)
        call.status = "completed"
        call.ended_at = now
        db.commit()
        assert not auth.validate_lifecycle_binding(db,ctx,observation,fence)
        with pytest.raises(ApiError):
            auth.require_live_call_binding(db,fence)


def test_fresh_gateway_credential_generations_reject_revocation_and_rotation(store, monkeypatch):
    from adapters.db.models.api_key import ApiKey
    from adapters.db.models.telephony import TelephonyCall, TelephonyPbxConnection, TelephonySoftphoneSession
    from adapters.db.models.user import User
    from app.core.security import hash_api_key
    from app.services.telephony import gateway_authorization as auth
    from app.services.telephony import gateway_credentials as credentials
    from app.services.telephony.gateway_lifecycle import BridgeObservation

    obs = BridgeObservation(201,101,str(uuid.uuid4()),301,1,str(uuid.uuid4()),str(uuid.uuid4()))
    fence = obs.new_fence()
    now = datetime.utcnow()
    with store.factory.begin() as db:
        db.add_all([
            ApiKey(id=91,user_id=1,key_type="session",key_hash=hash_api_key("ci-key")),
            TelephonyPbxConnection(id=101,business_id=201,name="synthetic",
                connector_token_hash=hash_api_key("ci-connector"),is_active=True),
            TelephonyCall(id=301,business_id=201,pbx_id=101,asterisk_uniqueid="ci-call",
                direction="outbound",status="answered",assigned_user_id=1),
            TelephonySoftphoneSession(id=1,session_id=obs.session_id,business_id=201,
                pbx_id=101,user_id=1,extension="100",mode="relay",state="in_call",
                call_id=301,media_ticket_hash=hash_api_key("ci-ticket"),
                expires_at=now+timedelta(minutes=2)),
        ])
    monkeypatch.setattr(auth,"is_business_member",lambda db,business,user: (business,user)==(201,1))
    monkeypatch.setattr(auth,"check_telephony_plugin_active",lambda db,business: business==201)
    monkeypatch.setattr(auth.telephony_service,"check_telephony_plugin_active",lambda db,business: business==201)
    monkeypatch.setattr(auth,"has_telephony_perm",lambda *args:True)
    monkeypatch.setattr(auth,"require_call_in_scope",lambda *args:None)
    monkeypatch.setattr(credentials,"_user_can_access_business",lambda db,user,business: (user,business)==(1,201))
    monkeypatch.setattr(credentials,"AuthContext",lambda **kwargs: SimpleNamespace(get_user_id=lambda:1))
    with store.factory() as db:
        original_get = db.get
        def get(model,identity,**kwargs):
            if model is User:
                return SimpleNamespace(is_active=identity==1)
            return original_get(model,identity,**kwargs)
        monkeypatch.setattr(db,"get",get)
        ctx = SimpleNamespace(api_key_id=91,get_user_id=lambda:1)
        client = credentials.capture_client(db,ctx,obs,api_key="ci-key",media_ticket="ci-ticket")
        connector = credentials.capture_connector(db,obs,connector_token="ci-connector")
        assert client.key_hash not in repr(client)
        assert connector.token_hash not in repr(connector)
        assert credentials.validate_credentials(db,obs,fence,client,connector)
        with pytest.raises(ApiError):
            credentials.capture_client(db,ctx,obs,api_key="wrong",media_ticket="ci-ticket")
        db.rollback()

        for model, identity, attr, changed in (
            (ApiKey,91,"revoked_at",now),
            (ApiKey,91,"expires_at",now-timedelta(seconds=1)),
            (ApiKey,91,"key_hash",hash_api_key("replacement")),
            (ApiKey,91,"key_type","personal"),
            (ApiKey,91,"key_type","mcp"),
            (TelephonySoftphoneSession,1,"media_ticket_hash",hash_api_key("replacement-ticket")),
            (TelephonySoftphoneSession,1,"state","ended"),
            (TelephonyPbxConnection,101,"connector_token_hash",hash_api_key("replacement-connector")),
            (TelephonyPbxConnection,101,"is_active",False),
            (TelephonyCall,301,"status","completed"),
        ):
            with store.factory.begin() as writer:
                row = writer.get(model,identity)
                previous = getattr(row,attr)
                setattr(row,attr,changed)
            assert not credentials.validate_credentials(db,obs,fence,client,connector), attr
            db.rollback()
            with store.factory.begin() as writer:
                setattr(writer.get(model,identity),attr,previous)
            assert credentials.validate_credentials(db,obs,fence,client,connector), attr
            db.rollback()
        monkeypatch.setattr(auth,"has_telephony_perm",lambda *args:False)
        assert not credentials.validate_credentials(db,obs,fence,client,connector)
        monkeypatch.setattr(auth,"has_telephony_perm",lambda *args:True)
        monkeypatch.setattr(credentials,"_user_can_access_business",lambda *args:False)
        assert not credentials.validate_credentials(db,obs,fence,client,connector)


def test_transactional_revocation_notifications_and_listener(store):
    import asyncio
    import psycopg2
    from adapters.db.models.api_key import ApiKey
    from adapters.db.models.telephony import TelephonyPbxConnection, TelephonyCall
    from adapters.db.repositories.api_key_repo import ApiKeyRepository
    from app.core.security import hash_api_key
    from app.services.telephony.gateway_revocation_events import (
        install_rehearsal_notifications, AuthorizationWakeup, NotificationPump,
    )

    with store.engine.begin() as conn:
        install_rehearsal_notifications(conn, store.schema)
    with store.factory.begin() as db:
        db.add_all([
            ApiKey(id=91,user_id=1,key_type="session",key_hash=hash_api_key("ci-key")),
            TelephonyPbxConnection(id=101,business_id=201,name="synthetic",
                connector_token_hash=hash_api_key("ci-connector"),is_active=True),
            TelephonyCall(id=301,business_id=201,pbx_id=101,asterisk_uniqueid="ci-call",
                direction="outbound",status="answered",assigned_user_id=1),
        ])

    class Coordinator:
        def __init__(self):
            self.checks = 0
            self.closed = False
            self.authorized = True

        async def tick(self):
            self.checks += 1
            with store.factory() as db:
                self.authorized = (db.get(ApiKey,91).revoked_at is None
                    and db.get(TelephonyPbxConnection,101).connector_token_hash == hash_api_key("ci-connector")
                    and db.get(TelephonyCall,301).status == "answered")

        async def close(self):
            self.closed = True

    async def scenario():
        args, kwargs = store.engine.dialect.create_connect_args(store.engine.url)
        connection = psycopg2.connect(*args, **kwargs)
        connection.autocommit = True
        coordinator = Coordinator()
        pump = NotificationPump(connection, AuthorizationWakeup([coordinator]))
        pump.start()
        worker = asyncio.create_task(pump.run())

        async def wait_for_check(expected):
            for _ in range(200):
                if coordinator.checks >= expected:
                    return
                if worker.done():
                    await worker
                    raise AssertionError("Listener stopped")
                await asyncio.sleep(0.01)
            raise AssertionError("Expected committed wakeup")

        try:
            await wait_for_check(1)
            assert coordinator.authorized
            # Rollback must not deliver a notification.
            with store.factory() as db:
                db.get(ApiKey,91).revoked_at = datetime.utcnow()
                db.flush()
                await asyncio.sleep(0.1)
                assert coordinator.checks == 1
                db.rollback()
            # Heartbeat/usage updates must not emit notifications either.
            with store.factory.begin() as db:
                db.get(ApiKey,91).last_used_at = datetime.utcnow()
            await asyncio.sleep(0.2)
            assert coordinator.checks == 1
            assert coordinator.authorized

            # Exercise the real existing session-revocation repository.
            with store.factory() as db:
                assert ApiKeyRepository(db).revoke_session(91,1)
            await wait_for_check(2)
            assert not coordinator.authorized

            with store.factory.begin() as db:
                db.get(ApiKey,91).revoked_at = None
            await wait_for_check(3)
            assert coordinator.authorized

            with store.factory.begin() as db:
                db.get(TelephonyPbxConnection,101).connector_token_hash = hash_api_key("rotated")
            await wait_for_check(4)
            assert not coordinator.authorized

            with store.factory.begin() as db:
                db.get(TelephonyPbxConnection,101).connector_token_hash = hash_api_key("ci-connector")
                db.get(TelephonyCall,301).status = "completed"
            await wait_for_check(5)
            assert not coordinator.authorized
            pump.local_changed()
            await wait_for_check(6)
        finally:
            pump.stop()
            await asyncio.wait_for(worker,timeout=5)
        assert coordinator.closed and connection.closed
    asyncio.run(scenario())


def test_revocation_wakeup_failure_closes_all_coordinators():
    import asyncio
    from app.services.telephony.gateway_revocation_events import AuthorizationWakeup

    class Coordinator:
        def __init__(self, fail=False):
            self.fail = fail
            self.closed = False
        async def tick(self):
            if self.fail:
                raise RuntimeError("synthetic renewal failure")
        async def close(self):
            self.closed = True

    async def scenario():
        first, second = Coordinator(True), Coordinator()
        wakeup = AuthorizationWakeup([first,second])
        with pytest.raises(RuntimeError):
            await wakeup.revalidate()
        assert first.closed and second.closed
    asyncio.run(scenario())


@pytest.mark.skipif(os.getenv("ARC_MEDIA_COMBINED_CI") != "1", reason="combined disposable PostgreSQL and Redis only")
@pytest.mark.parametrize("change", ["logout", "connector_rotation", "permission", "call_end", "private_auth", "private_auth_turnover"])
def test_combined_runtime_revocation(store, monkeypatch, change):
    """Actual DB rows, committed NOTIFY, Redis authority and routed ASGI frames."""
    import asyncio
    import psycopg2
    import httpx
    from adapters.db.models.api_key import ApiKey
    from adapters.db.models.business import Business, BusinessType, BusinessField
    from adapters.db.models.business_permission import BusinessPermission
    from adapters.db.models.user import User
    from adapters.db.models.telephony import TelephonyPbxConnection, TelephonyCall, TelephonySoftphoneSession
    from adapters.db.repositories.api_key_repo import ApiKeyRepository
    from app.core.auth_dependency import AuthContext
    from app.core.security import hash_api_key
    from app.services.telephony import gateway_authorization as auth, gateway_credentials as credentials
    from app.services.telephony.distributed_gateway import MediaGateway
    from app.services.telephony.gateway_grants import BridgeGrantStore
    from app.services.telephony.gateway_lifecycle_host import CredentialBoundLifecycle
    from app.services.telephony.gateway_revocation_events import install_rehearsal_notifications
    from app.services.telephony.gateway_runtime import IntegratedMediaRuntime, build_rehearsal_app
    from app.services.telephony.gateway_supervisor import GatewaySupervisor
    from app.services.telephony.media_hub import TelephonyMediaHub, SoftphoneClientLink
    from app.services.telephony.distributed_ownership import ownership_key
    from tests.test_arc_media_gateway import ready_client

    assert os.getenv("ARC_REDIS_TLS_CI") == "1"
    sid,bid,audio = [str(uuid.uuid4()) for _ in range(3)]
    with store.engine.begin() as conn:
        assert conn.scalar(sa.text("SELECT ssl FROM pg_stat_ssl WHERE pid=pg_backend_pid()")) is True
        install_rehearsal_notifications(conn,store.schema)
    with store.factory.begin() as db:
        db.add_all([
            User(id=1,password_hash="synthetic-not-a-password",referral_code="ci-operator",app_permissions={}),
            User(id=2,password_hash="synthetic-not-a-password",referral_code="ci-owner",app_permissions={}),
            Business(id=201,name="CI synthetic",business_type=BusinessType.COMPANY,
                     business_field=BusinessField.SERVICE,owner_id=2),
            BusinessPermission(id=1,business_id=201,user_id=1,
                business_permissions={"join":True,"telephony":{"softphone":True}}),
            ApiKey(id=91,user_id=1,key_type="session",key_hash=hash_api_key("ci-key")),
            TelephonyPbxConnection(id=101,business_id=201,name="synthetic",
                connector_token_hash=hash_api_key("ci-connector"),is_active=True),
            TelephonyCall(id=301,business_id=201,pbx_id=101,asterisk_uniqueid="ci-call",
                direction="outbound",status="answered",assigned_user_id=1),
            TelephonySoftphoneSession(id=1,session_id=sid,business_id=201,pbx_id=101,
                user_id=1,extension="100",mode="relay",state="in_call",call_id=301,
                media_ticket_hash=hash_api_key("ci-ticket"),expires_at=datetime.utcnow()+timedelta(minutes=2)),
        ])
    if change=="private_auth_turnover":
        from app.services.telephony.gateway_edge_preflight import probe_postgres,probe_release_identity,EXPECTED_EDGE_REVISION
        from psycopg2 import sql
        args,kwargs=store.engine.dialect.create_connect_args(store.engine.url)
        probe=psycopg2.connect(*args,**kwargs)
        try:
            probe.autocommit=True
            with probe.cursor() as cur:
                cur.execute(sql.SQL("SET search_path TO {}").format(sql.Identifier(store.schema)))
            assert probe_release_identity(probe,expected_database="rehearsal")=={
                "database_identity_verified":True,"migration_revision_verified":True,
                "revision":EXPECTED_EDGE_REVISION}
            with pytest.raises(RuntimeError):
                probe_release_identity(probe,expected_database="wrong-database")
            result=probe_postgres(probe,business_id=201,pbx_id=101,
                token_digest=hash_api_key("ci-connector"))
            assert result["listen_verified"] and result["connector_scope_verified"]
            assert result["notification_trigger_name_count"]==15
            for wrong in (dict(business_id=202,pbx_id=101,token_digest=hash_api_key("ci-connector")),
                          dict(business_id=201,pbx_id=101,token_digest=hash_api_key("wrong"))):
                with pytest.raises(RuntimeError):
                    probe_postgres(probe,**wrong)
            with probe.cursor() as cur:
                cur.execute("SELECT pg_listening_channels()")
                assert cur.fetchall()==[]
        finally:
            probe.close()
    # Licensing is the only authorization dependency substituted. User, key,
    # membership, permission, PBX, call and session queries remain real.
    monkeypatch.setattr(auth,"check_telephony_plugin_active",lambda db,business: business==201)
    monkeypatch.setattr(auth.telephony_service,"check_telephony_plugin_active",lambda db,business: business==201)
    if change=="private_auth_turnover":
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from adapters.api.v1 import telephony as connector_api
        from adapters.db.models.telephony import TelephonyPbxConnection
        app=FastAPI()
        app.include_router(connector_api.router,prefix="/api/v1")
        def database():
            with store.factory() as db:
                yield db
        app.dependency_overrides[connector_api.get_db]=database
        path="/api/v1/telephony/connector/preflight"
        nonce="a"*32
        headers={"Authorization":"Bearer ci-connector","X-Hesabix-Business-Id":"201","X-Hesabix-Pbx-Id":"101"}
        with store.factory() as db:
            before=db.get(TelephonyPbxConnection,101).last_seen_at
        with TestClient(app) as client:
            valid=client.get(path,params={"nonce":nonce},headers=headers)
            assert valid.status_code==200 and valid.headers["cache-control"]=="no-store"
            assert valid.json()["data"]=={"protocol":"arc-connector-preflight-v1","nonce":nonce,
                "business_id":201,"pbx_id":101,"authorized":True}
            assert client.get(path,params={"nonce":nonce},headers=dict(headers,Authorization="Bearer wrong")).status_code==401
            assert client.get(path,params={"nonce":nonce},headers={**headers,"X-Hesabix-Pbx-Id":"102"}).status_code==401
            assert client.get(path,params={"nonce":"invalid"},headers=headers).status_code==422
        with store.factory() as db:
            assert db.get(TelephonyPbxConnection,101).last_seen_at==before
    if change in ("private_auth","private_auth_turnover"):
        asyncio.run(_private_authenticated_routes(store,monkeypatch,sid,bid,audio,
            turnover=change=="private_auth_turnover"))
        return

    class LegacySocket:
        def __init__(self):
            self.messages = []
        async def close(self,**kwargs):
            pass
        async def send_json(self,payload):
            self.messages.append(payload)

    class Peer:
        def __init__(self,app,token):
            self.incoming,self.outgoing = asyncio.Queue(),asyncio.Queue()
            self.incoming.put_nowait({"type":"websocket.connect"})
            scope = {"type":"websocket","path":"/media/rehearsal","root_path":"",
                     "scheme":"ws","query_string":b"","headers":[],"subprotocols":[],
                     "asgi":{"version":"3.0","spec_version":"2.4"}}
            self.task = asyncio.create_task(app(scope,self.incoming.get,self.outgoing.put))
            self.token = token

        async def receive(self):
            return await asyncio.wait_for(self.outgoing.get(),timeout=5)

        async def connect(self):
            assert (await self.receive())["type"] == "websocket.accept"
            await self.incoming.put({"type":"websocket.receive","text":self.token})
            assert (await self.receive())["type"] == "websocket.send"

        async def close(self):
            if not self.task.done():
                self.task.cancel()
            await asyncio.gather(self.task,return_exceptions=True)

    async def scenario():
        redis = await ready_client()
        grants = BridgeGrantStore(redis)
        hub = TelephonyMediaHub()
        runtime = None
        listener = None
        peers = []
        try:
            legacy_tunnel,legacy_client = LegacySocket(),LegacySocket()
            from app.services.telephony.gateway_credential_registry import CredentialHostRegistry
            registry = CredentialHostRegistry(hub=hub,store=grants,session_factory=store.factory,
                business_id=201,pbx_id=101)
            registry.attach()
            assert hub.credential_registry is registry
            with store.factory() as db:
                row = auth.softphone_service.get_session_by_ticket(db,sid,"ci-ticket")
                client_auth = credentials.snapshot_client_handshake(db,row,
                    api_key="ci-key",media_ticket="ci-ticket")
                pbx = auth.telephony_service.authenticate_connector(db,token="ci-connector",
                    business_id=201,pbx_id=101)
                connector_auth = credentials.snapshot_connector_handshake(db,pbx,connector_token="ci-connector")
                with pytest.raises(Exception):
                    credentials.snapshot_client_handshake(db,row,api_key="wrong",media_ticket="ci-ticket")
                with pytest.raises(Exception):
                    credentials.snapshot_connector_handshake(db,pbx,connector_token="wrong")
            old = await hub.register_tunnel(business_id=201,pbx_id=101,websocket=LegacySocket())
            assert registry.remember_connector(old,connector_auth)
            tunnel = await hub.register_tunnel(business_id=201,pbx_id=101,websocket=legacy_tunnel)
            assert not registry.remember_connector(old,connector_auth)
            link = SoftphoneClientLink(sid,201,101,1,"100",legacy_client)
            await hub.register_client(link)
            assert registry.remember_client(link,client_auth)
            assert await hub.ensure_bridge_active(session_id=sid,bridge_id=bid,
                                                audiosocket_uuid=audio,call_id=301)
            capture = hub.capture_active_bridge(sid)
            assert capture
            obs = capture[0]
            with store.factory() as db:
                ctx = AuthContext(user=db.get(User,1),api_key_id=91,business_id=201,db=db)
                client = credentials.capture_client(db,ctx,obs,api_key="ci-key",media_ticket="ci-ticket")
                connector = credentials.capture_connector(db,obs,connector_token="ci-connector")
            evidence = {"business_id":201,"pbx_id":101,"session_id":sid,"call_id":301,"audio_uuid":audio}
            # Old tunnel snapshot cannot be inherited by its replacement.
            assert registry.resolve(evidence) is None
            assert registry.remember_connector(tunnel,connector_auth)
            registry.forget_connector(old)
            assert registry.resolve(dict(evidence,call_id=302)) is None
            host = registry.resolve(evidence)
            assert isinstance(host,CredentialBoundLifecycle)
            assert host.client==client and host.connector==connector
            assert registry.resolve(evidence) is None
            registry.close()
            assert hub.credential_registry is None
            args,kwargs = store.engine.dialect.create_connect_args(store.engine.url)
            listener = psycopg2.connect(*args,**kwargs)
            listener.autocommit = True
            assert listener.info.ssl_in_use
            runtime = IntegratedMediaRuntime(supervisor=GatewaySupervisor(MediaGateway(redis)),
                store=grants,hub=hub,hosts=[host],listener_connection=listener)
            app = build_rehearsal_app(runtime)
            async def health():
                async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                        base_url="http://rehearsal.invalid") as http:
                    return await http.get("/healthz")
            assert (await health()).status_code == 503
            async with app.router.lifespan_context(app):
                response = await health()
                assert response.status_code == 200
                assert response.headers["cache-control"] == "no-store"
                assert response.json()["production_ready"] is False
                assert response.json()["active_bridges"] == 1
                handle = runtime.handle_for(host)
                assert runtime.ready and handle
                # Trusted issuance callbacks still run the production credential capture checks.
                async def client_role(fence):
                    with store.factory() as db:
                        ctx = AuthContext(user=db.get(User,1),api_key_id=91,business_id=201,db=db)
                        snapshot = credentials.capture_client(db,ctx,obs,api_key="ci-key",media_ticket="ci-ticket")
                        return "client" if snapshot == client else None
                async def tunnel_role(fence):
                    with store.factory() as db:
                        snapshot = credentials.capture_connector(db,obs,connector_token="ci-connector")
                        return "tunnel" if snapshot == connector else None
                client_token = await runtime.issue(handle,authorize=client_role)
                tunnel_token = await runtime.issue(handle,authorize=tunnel_role)
                pending_token = await runtime.issue(handle,authorize=client_role)
                assert client_token and tunnel_token and pending_token
                one,two = Peer(app,client_token),Peer(app,tunnel_token)
                peers.extend([one,two])
                await one.connect()
                await two.connect()
                for source,target,frame in ((one,two,b"\x01\x00"*160),(two,one,b"\x02\x00"*160)):
                    await source.incoming.put({"type":"websocket.receive","bytes":frame})
                    assert (await target.receive())["bytes"] == frame

                # Track an actual listener wakeup, not just periodic validation.
                wake = asyncio.Event()
                original = runtime.pump.wakeup.revalidate
                async def observed():
                    await original()
                    wake.set()
                monkeypatch.setattr(runtime.pump.wakeup,"revalidate",observed)
                with store.factory() as db:
                    db.get(ApiKey,91).revoked_at = datetime.utcnow()
                    db.flush()
                    db.rollback()
                await asyncio.sleep(0.15)
                assert not wake.is_set() and runtime.handle_for(host) is handle

                def commit_change():
                    with store.factory() as db:
                        if change == "logout":
                            assert ApiKeyRepository(db).revoke_session(91,1)
                            return
                        if change == "connector_rotation":
                            db.get(TelephonyPbxConnection,101).connector_token_hash = hash_api_key("rotated")
                        elif change == "permission":
                            db.get(BusinessPermission,1).business_permissions = {"join":True,"telephony":{"softphone":False}}
                        else:
                            row = db.get(TelephonyCall,301)
                            row.status = "completed"
                            row.ended_at = datetime.utcnow()
                        db.commit()
                await asyncio.to_thread(commit_change)
                await asyncio.wait_for(wake.wait(),timeout=5)
                assert runtime.handle_for(host) is None
                assert await redis.get(handle.fence.key) is None
                assert await grants.consume(pending_token) is None
                assert await grants.consume(client_token) is None
                assert await runtime.issue(handle,authorize=client_role) is None
                for peer in (one,two):
                    message = await peer.receive()
                    assert message["type"] == "websocket.close" and message["code"] == 1008
                    await asyncio.wait_for(peer.task,timeout=5)
                assert await redis.get(ownership_key(201,101,"client",sid)) is None
                assert await redis.get(ownership_key(201,101,"tunnel")) is None
                assert not any(m.get("type") == "bridge.stop" for m in legacy_tunnel.messages)
                assert runtime.health()["active_bridges"] == 0
                assert runtime.health()["active_sockets"] == 0
            assert listener.closed
            assert runtime.health()["state"] == "closed"
            assert (await health()).status_code == 503
        finally:
            if runtime is not None:
                await runtime.close()
            elif listener is not None and not listener.closed:
                listener.close()
            for peer in peers:
                await peer.close()
            await redis.aclose()
    asyncio.run(scenario())


async def _private_authenticated_routes(store,monkeypatch,sid,bid,audio,*,turnover=False):
    """Real WS handlers, migrated PostgreSQL and Redis; synthetic ASGI peers."""
    import asyncio
    import importlib
    import json
    import socket
    import psycopg2
    from adapters.api.v1 import telephony_softphone_ws as ws
    from adapters.db.models.api_key import ApiKey
    from adapters.db.models.telephony import TelephonySoftphoneSession
    from app.services.telephony.gateway_ami_observer import AmiLifecycleObserver,run_dispatch_evidence
    from app.services.telephony.gateway_credential_registry import CredentialHostRegistry
    from app.services.telephony.gateway_grants import TunnelSessionStore
    from app.services.telephony.gateway_private_app import build_private_multiplex_app
    from app.services.telephony.gateway_runtime import IntegratedMediaRuntime
    from app.services.telephony.gateway_supervisor import GatewaySupervisor
    from app.services.telephony.distributed_gateway import MediaGateway
    from app.services.telephony.media_hub import TelephonyMediaHub
    from tests.test_arc_media_gateway import ready_client

    async def until(predicate,timeout=5):
        async with asyncio.timeout(timeout):
            while not predicate():
                await asyncio.sleep(.01)

    hub = TelephonyMediaHub()
    monkeypatch.setattr(importlib.import_module("app.services.telephony.media_hub"),"media_hub",hub)
    monkeypatch.setattr(ws,"media_hub",hub)
    monkeypatch.setattr(ws.soft_svc,"media_hub",hub)
    monkeypatch.setattr(ws,"_db",store.factory)
    redis = await ready_client()
    grants = TunnelSessionStore(redis)
    args,kwargs = store.engine.dialect.create_connect_args(store.engine.url)
    listener = psycopg2.connect(*args,**kwargs)
    listener.autocommit = True
    registry = CredentialHostRegistry(hub=hub,store=grants,session_factory=store.factory,
        business_id=201,pbx_id=101,recycle=turnover)
    runtime = IntegratedMediaRuntime(supervisor=GatewaySupervisor(MediaGateway(redis)),
        store=grants,hub=hub,hosts=[],listener_connection=listener,allow_empty=True,
        distributed_client_scope=(201,101),recycle_hosts=turnover)
    app = build_private_multiplex_app(runtime,credential_registry=registry)
    observer = AmiLifecycleObserver(runtime,business_id=201,pbx_id=101,recycle=turnover)
    local,peer = socket.socketpair(socket.AF_UNIX,socket.SOCK_SEQPACKET)
    tasks = []
    evidence_task = None

    async def connect(path,auth,*,valid=True):
        incoming,outgoing = asyncio.Queue(),asyncio.Queue()
        incoming.put_nowait({"type":"websocket.connect"})
        scope = {"type":"websocket","path":path,"root_path":"","scheme":"wss",
            "query_string":b"","headers":[],"subprotocols":[],"client":("127.0.0.1",12345),
            "server":("127.0.0.1",443),"asgi":{"version":"3.0","spec_version":"2.4"}}
        task = asyncio.create_task(app(scope,incoming.get,outgoing.put))
        tasks.append((task,incoming))
        assert (await asyncio.wait_for(outgoing.get(),5))["type"]=="websocket.accept"
        incoming.put_nowait({"type":"websocket.receive","text":json.dumps(auth)})
        result = await asyncio.wait_for(outgoing.get(),5)
        if valid:
            assert result["type"]=="websocket.send" and json.loads(result["text"])["type"]=="auth_ok"
        else:
            assert result["type"]=="websocket.close"
        return incoming,outgoing

    client_auth = {"type":"auth","api_key":"ci-key","session_id":sid,
        "media_ticket":"ci-ticket","business_id":201}
    connector_auth = {"type":"auth","connector_token":"ci-connector","business_id":201,"pbx_id":101}
    data = {"type":"confirmed","business_id":201,"pbx_id":101,"session_id":sid,
        "call_id":301,"audio_uuid":audio,"command_id":"ci-auth",
        "action_id":"ci-auth-action","unique_id":"ci-auth-leg"}
    try:
        async with app.app.app.router.lifespan_context(app.app.app):
            assert hub.credential_registry is registry
            assert runtime.health()["lifetime_admission_limit"]==(64 if turnover else 4)
            assert not any(r.path=="/media/rehearsal" for r in app.app.app.routes)
            await connect("/ws/telephony/softphone",dict(client_auth,api_key="bad"),valid=False)
            await connect("/ws/telephony/connector/media",dict(connector_auth,connector_token="bad"),valid=False)
            tunnel_in,_ = await connect("/ws/telephony/connector/media",connector_auth)
            from adapters.db.models.telephony import TelephonyExtension,TelephonyUserExtension
            from app.services.telephony.gateway_hangup_control import _generation
            from app.core.security import hash_api_key
            with store.factory.begin() as db:
                db.add(TelephonyExtension(id=11,business_id=201,pbx_id=101,extension="100",is_active=True))
                db.add(TelephonyUserExtension(id=12,business_id=201,pbx_id=101,user_id=1,
                    extension_id=11,endpoint_mode="relay",is_primary=True))
                row=db.get(TelephonySoftphoneSession,1)
                row.state="creating"
                row.call_id=None
                row.media_edge_node="prior-boot"
                row.connector_tunnel_id=registry._connector[0].tunnel_id
                row.client_info={"edge_handshake_key_id":91,"edge_handshake_generation":
                    _generation(hash_api_key("ci-key"),row.media_ticket_hash,hash_api_key("ci-connector"))}
            if turnover:
                # A separate Python interpreter consumes a disposable ticket
                # and exits, leaving only the durable PostgreSQL admission.
                # A second process must not claim it even with the same boot
                # and tunnel values. The real WS handler must also reject it.
                import subprocess
                import sys
                spent_sid=str(uuid.uuid4())
                spent_ticket="ci-spent-ticket"
                boot=hub.node_id
                tunnel_id=registry._connector[0].tunnel_id
                with store.factory.begin() as db:
                    db.add(TelephonySoftphoneSession(id=99,session_id=spent_sid,
                        business_id=201,pbx_id=101,user_id=1,extension="100",mode="relay",
                        state="creating",media_ticket_hash=hash_api_key(spent_ticket),
                        media_edge_node=boot,connector_tunnel_id=tunnel_id,
                        expires_at=datetime.utcnow()+timedelta(minutes=2),
                        client_info={"edge_handshake_key_id":91,"edge_handshake_generation":
                            _generation(hash_api_key("ci-key"),hash_api_key(spent_ticket),hash_api_key("ci-connector"))}))
                script = """
import sys
import sqlalchemy as sa
from sqlalchemy.orm import sessionmaker
from app.core.settings import get_settings
from app.core.security import hash_api_key
from app.services.telephony import gateway_authorization as auth
from app.services.telephony.gateway_session_control import claim_private_handshake
schema,sid,node,tunnel,expected=sys.argv[1:]
assert schema.startswith("arc_tel_ci_") and len(schema)==len("arc_tel_ci_")+32
url=sa.engine.make_url(get_settings().postgresql_dsn)
assert url.host=="127.0.0.1" and url.database=="rehearsal"
engine=sa.create_engine(url)
factory=sessionmaker(bind=engine.execution_options(schema_translate_map={None:schema}),
    expire_on_commit=False)
auth.check_telephony_plugin_active=lambda db,business: business==201
auth.telephony_service.check_telephony_plugin_active=lambda db,business: business==201
try:
    claimed=claim_private_handshake(factory,201,101,"ci-key","ci-spent-ticket",
        sid,node,tunnel,hash_api_key("ci-connector"))
    assert bool(claimed)==(expected=="accept")
finally:
    engine.dispose()
"""
                def process_claim(node,expected):
                    subprocess.run([sys.executable,"-c",script,store.schema,spent_sid,
                        node,tunnel_id,expected],check=True,timeout=30,capture_output=True)
                await asyncio.to_thread(process_claim,boot,"accept")
                await asyncio.to_thread(process_claim,boot,"deny")
                await asyncio.to_thread(process_claim,"media-"+uuid.uuid4().hex,"deny")
                await connect("/ws/telephony/softphone",dict(client_auth,
                    session_id=spent_sid,media_ticket=spent_ticket),valid=False)
                assert hub.get_client(spent_sid) is None
                from app.services.telephony.gateway_session_control import end_private_socket
                end_private_socket(store.factory,201,101,1,spent_sid,"ci_reconciled")
                print("ARC_EDGE_RESTART_CI durable handshake spent across fresh Python processes",flush=True)
            await connect("/ws/telephony/softphone",client_auth,valid=False)
            with store.factory.begin() as db:
                row=db.get(TelephonySoftphoneSession,1)
                assert row.state=="creating"
                row.media_edge_node=hub.node_id
                row.connector_tunnel_id="prior-tunnel"
            await connect("/ws/telephony/softphone",client_auth,valid=False)
            with store.factory.begin() as db:
                db.get(TelephonySoftphoneSession,1).connector_tunnel_id=registry._connector[0].tunnel_id
            client_in,client_out = await connect("/ws/telephony/softphone",client_auth)
            original_link=hub.get_client(sid)
            await connect("/ws/telephony/softphone",client_auth,valid=False)
            assert hub.get_client(sid) is original_link
            assert sid in registry._clients and registry._connector is not None
            import httpx
            path="/api/v1/telephony/business/201/softphone/edge-status"
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app,client=("127.0.0.1",12345)),
                    base_url="https://127.0.0.1") as client:
                headers={"Authorization":"ApiKey ci-key"}
                result=await client.get(path,params={"session_id":sid},headers=headers)
                assert result.status_code==200 and result.headers["cache-control"]=="no-store"
                data_status=result.json()["data"]
                assert data_status["node_id"]==hub.node_id and data_status["ws_client_connected"]
                assert data_status["connector_authenticated"] and data_status["mutating_control_enabled"]
                assert not data_status["call_dispatch_enabled"]
                session_path=path.replace("edge-status","sessions/"+sid)
                with store.factory() as db:
                    old_expiry=db.get(TelephonySoftphoneSession,1).expires_at
                hb=await client.post(session_path+"/heartbeat",headers=headers,json={})
                assert hb.status_code==200 and hb.json()["data"]["session_id"]==sid
                with store.factory() as db:
                    assert db.get(TelephonySoftphoneSession,1).expires_at>old_expiry
                assert (await client.post(session_path+"/heartbeat",headers={"Authorization":"ApiKey wrong"})).status_code==403
                assert (await client.delete(session_path.replace("/201/","/202/"),headers=headers)).status_code==404
                assert (await client.post(session_path+"/heartbeat",headers=headers,json={"state":"ended"})).status_code==400
                assert (await client.get(path,headers={"Authorization":"ApiKey invalid"})).status_code==403
                assert (await client.get(path.replace("/201/","/202/"),headers=headers)).status_code==404
                assert (await client.get(path,params={"session_id":str(uuid.uuid4())},headers=headers)).status_code==403
                assert (await client.post(path.replace("edge-status","calls"),headers=headers,json={})).status_code==400
            # A live session is never replaced by creation. The fixture
            # includes a primary relay extension for the same user.
            create_path=path.replace("edge-status","sessions")
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app,client=("127.0.0.1",12345)),
                    base_url="https://127.0.0.1") as client:
                assert (await client.post(create_path,headers=headers,json={"mode":"relay"})).status_code==409
                assert (await client.post(create_path,headers=headers,json={"mode":"direct"})).status_code==400
                assert (await client.post(create_path,headers=headers,json={"pbx_id":102})).status_code==400
                assert (await client.post(create_path,headers={"Authorization":"ApiKey wrong"},json={})).status_code==403
            # Trusted call control installs the initial binding after auth.
            with store.factory.begin() as db:
                db.get(TelephonySoftphoneSession,1).call_id=301
            # Existing outbound call may not be answered as inbound.
            with store.factory() as db:
                with pytest.raises(ApiError) as exc:
                    ws.soft_svc.enqueue_answer_inbound(db,201,1,301,{"session_id":sid})
                assert exc.value.status_code==409
                db.rollback()
                assert db.query(TelephonyCommand).count()==0
            # Auth registers the session; trusted call control has now bound it.
            with store.factory.begin() as db:
                db.get(TelephonySoftphoneSession,1).state = "in_call"
            started = asyncio.Event()
            def begin(identity):
                attempt = registry.begin_evidence_join(identity)
                assert attempt is not None
                started.set()
                return attempt
            evidence_task = asyncio.create_task(run_dispatch_evidence(observer,local,registry.resolve,begin_join=begin))
            peer.send(json.dumps(data).encode("ascii"))
            await asyncio.wait_for(started.wait(),1)
            assert not runtime._handles
            # Real connector handler, delayed bridge.active after evidence.
            tunnel_in.put_nowait({"type":"websocket.receive","text":json.dumps({
                "type":"bridge.active","session_id":sid,"bridge_id":bid,
                "audiosocket_uuid":audio,"call_id":301})})
            await until(lambda:sid in runtime.client_router._bindings)
            handle = next(iter(runtime._handles.values()))[1]
            assert await redis.exists(handle.fence.key)
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app,client=("127.0.0.1",12345)),
                    base_url="https://127.0.0.1") as client:
                dtmf_path=path.replace("edge-status","calls/301/dtmf")
                digit={"session_id":sid,"request_id":str(uuid.uuid4()),"digit":"5"}
                assert (await client.post(dtmf_path,headers=headers,json=dict(digit,digit="12"))).status_code==400
                assert (await client.post(dtmf_path,headers=headers,json=dict(digit,channel="spoof"))).status_code==400
                assert (await client.post(dtmf_path.replace("/301/","/302/"),headers=headers,json=digit)).status_code==409
                assert (await client.post(dtmf_path,headers=headers,json=digit)).status_code==403
                with store.factory.begin() as db:
                    from adapters.db.models.telephony import TelephonyPbxConnection
                    pbx_row=db.get(TelephonyPbxConnection,101)
                    pbx_row.settings={**(pbx_row.settings or {}),"arc_edge_dtmf_enabled":True}
                assert (await client.post(dtmf_path,headers=headers,json=digit)).status_code==409
                with store.factory() as db:
                    assert db.query(TelephonyCommand).count()==0
            # A legacy JSON DTMF attempt cannot bypass the private REST fence.
            # Ping is an ordered barrier on the same socket.
            client_in.put_nowait({"type":"websocket.receive","text":json.dumps({
                "type":"dtmf","call_id":301,"digit":"5","request_id":str(uuid.uuid4())})})
            client_in.put_nowait({"type":"websocket.receive","text":json.dumps({
                "type":"ping","ts":"dtmf-rejected-barrier"})})
            async with asyncio.timeout(5):
                while True:
                    reply=await client_out.get()
                    if reply.get("text"):
                        payload=json.loads(reply["text"])
                        if payload.get("type")=="pong" and payload.get("ts")=="dtmf-rejected-barrier":
                            break
            with store.factory() as db:
                assert db.query(TelephonyCommand).count()==0
            # Pin the same socket pair; a duplicate confirmation is inert.
            peer.send(json.dumps(data).encode("ascii"))
            await asyncio.sleep(.05)
            assert len(runtime._handles)==1
            if turnover:
                async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app,client=("127.0.0.1",12345)),
                        base_url="https://127.0.0.1") as client:
                    ended=await client.delete(session_path,headers=headers)
                    assert ended.status_code==200 and ended.json()["data"]["state"]=="ended"
                    again=await client.delete(session_path,headers=headers)
                    assert again.status_code==200 and again.json()["data"]["ended_at"]==ended.json()["data"]["ended_at"]
                    assert (await client.post(session_path+"/heartbeat",headers=headers)).status_code==409
                    assert hub.get_client(sid) is None
                with store.factory() as db:
                    assert db.get(TelephonySoftphoneSession,1).ended_at is not None
                    assert db.query(TelephonyCommand).count()==0
                # LIKE INCLUDING ALL may share the public serial default.
                # Use a disposable schema-local sequence for the new row.
                with store.engine.begin() as conn:
                    conn.execute(sa.text(f"CREATE SEQUENCE {store.schema}.ci_session_seq START 1000"))
                    conn.execute(sa.text(f"ALTER TABLE {store.schema}.telephony_softphone_sessions ALTER COLUMN id SET DEFAULT nextval('{store.schema}.ci_session_seq'::regclass)"))
                async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app,client=("127.0.0.1",12345)),
                        base_url="https://127.0.0.1") as client:
                    # The ended session had a call: it cannot be recovered.
                    assert (await client.post(create_path,headers=headers,json={"recover_from":sid})).status_code==409
                    assert (await client.post(create_path,headers=headers,json={"recover_from":"bad"})).status_code==400
                    assert (await client.post(create_path,headers=headers,json={"client_info":{"edge_recovery_consumed":True}})).status_code==400
                    assert (await client.post(create_path,headers=headers,json={})).status_code==409
                    # Synthetic terminal CDR, not a production reconciliation mechanism.
                    from adapters.db.models.telephony import TelephonyCall
                    with store.factory.begin() as db:
                        call=db.get(TelephonyCall,301)
                        call.status="completed"
                        call.ended_at=datetime.utcnow()
                    created=await client.post(create_path,headers=headers,json={"mode":"relay","client_info":{"client":"ci"}})
                    assert created.status_code==200,created.text
                    new=created.json()["data"]
                    new_sid=new["session"]["session_id"]
                    assert new_sid!=sid and new["session"]["state"]=="creating"
                    assert new["session"]["media_edge_node"]==hub.node_id
                    assert new["media_ticket"].startswith("hsx_media_")
                    assert "edge_handshake_generation" not in new["session"]["client_info"]
                    assert "edge_handshake_key_id" not in new["session"]["client_info"]
                    assert (await client.post(create_path,headers=headers,json={})).status_code==409
                    from app.core.security import hash_api_key
                    with store.factory() as db:
                        row=db.query(TelephonySoftphoneSession).filter_by(session_id=new_sid).one()
                        assert row.media_ticket_hash==hash_api_key(new["media_ticket"])
                        assert row.media_ticket_hash!=new["media_ticket"]
                    await connect("/ws/telephony/softphone",dict(client_auth,session_id=new_sid,
                        media_ticket=new["media_ticket"]))
                    assert hub.get_client(new_sid) is not None
                    call_path=path.replace("edge-status","calls")
                    request={"session_id":new_sid,"request_id":str(uuid.uuid4()),"destination":"100"}
                    assert (await client.post(call_path,headers=headers,json=request)).status_code==403
                    from adapters.db.models.telephony import TelephonyPbxConnection,TelephonyCall
                    with store.factory.begin() as db:
                        db.get(TelephonyPbxConnection,101).settings={"arc_edge_outbound_enabled":True,
                            "arc_edge_outbound_context":"arc-ci-echo"}
                    with store.engine.begin() as conn:
                        for table in ("telephony_calls","telephony_commands"):
                            conn.execute(sa.text(f"CREATE SEQUENCE {store.schema}.ci_{table}_seq START 1000"))
                            conn.execute(sa.text(f"ALTER TABLE {store.schema}.{table} ALTER COLUMN id SET DEFAULT nextval('{store.schema}.ci_{table}_seq'::regclass)"))
                    assert (await client.post(call_path,headers=headers,json=dict(request,destination="100@other"))).status_code==400
                    accepted=await client.post(call_path,headers=headers,json=request)
                    assert accepted.status_code==200,accepted.text
                    queued=accepted.json()["data"]
                    assert queued["command_status"]=="pending" and not queued["ami_confirmed"]
                    repeat=await client.post(call_path,headers=headers,json=request)
                    assert repeat.status_code==200
                    assert repeat.json()["data"]["command_id"]==queued["command_id"]
                    assert repeat.json()["data"]["replayed"]
                    assert (await client.post(call_path,headers=headers,json=dict(request,destination="101"))).status_code==409
                    assert (await client.post(call_path,headers=headers,json=dict(request,request_id=str(uuid.uuid4())))).status_code==409
                    with store.factory() as db:
                        assert db.query(TelephonyCall).count()==2 and db.query(TelephonyCommand).count()==1
                        items=poll_commands(db,db.get(TelephonyPbxConnection,101))
                        assert len(items)==1 and items[0]["command_id"]==queued["command_id"]
                        assert "edge_key_id" not in items[0] and "edge_control_version" not in items[0]
                        assert not poll_commands(db,db.get(TelephonyPbxConnection,101))
                    assert (await client.delete(create_path+"/"+new_sid,headers=headers)).status_code==200
                    assert hub.get_client(new_sid) is None
                    # A second isolated session's queued command loses
                    # authorization before poll; never hand it to AMI.
                    assert (await client.post(create_path,headers=headers,json={})).status_code==409
                    with store.factory.begin() as db:
                        call=db.get(TelephonyCall,queued["call"]["id"])
                        call.status="completed"
                        call.ended_at=datetime.utcnow()
                    assert (await client.post(create_path,headers=headers,json={})).status_code==409
                    with store.factory() as db:
                        ack_command(db,db.get(TelephonyPbxConnection,101),queued["command_id"],
                            {"accepted":True,"dispatch_state":"ami_confirmed"})
                    second=await client.post(create_path,headers=headers,json={})
                    assert second.status_code==200,second.text
                    second=second.json()["data"]
                    second_sid=second["session"]["session_id"]
                    await connect("/ws/telephony/softphone",dict(client_auth,session_id=second_sid,
                        media_ticket=second["media_ticket"]))
                    blocked=await client.post(call_path,headers=headers,json={"session_id":second_sid,
                        "request_id":str(uuid.uuid4()),"destination":"100"})
                    assert blocked.status_code==200,blocked.text
                    blocked_id=blocked.json()["data"]["command_id"]
                    assert (await client.delete(create_path+"/"+second_sid,headers=headers)).status_code==200
                    with store.factory() as db:
                        assert not poll_commands(db,db.get(TelephonyPbxConnection,101))
                        command=db.query(TelephonyCommand).filter_by(command_id=blocked_id).one()
                        assert command.status=="failed" and command.result_payload["dispatch_state"]=="edge_authorization_denied"
                    print("ARC_EDGE_OUTBOUND_CI verified scoped enqueue, exact replay, one poll and ended-session denial",flush=True)
                    with store.factory.begin() as db:
                        call=db.get(TelephonyCall,blocked.json()["data"]["call"]["id"])
                        call.status="failed"
                        call.ended_at=datetime.utcnow()
                    third=await client.post(create_path,headers=headers,json={})
                    assert third.status_code==200,third.text
                    third=third.json()["data"]
                    third_sid=third["session"]["session_id"]
                    await connect("/ws/telephony/softphone",dict(client_auth,session_id=third_sid,
                        media_ticket=third["media_ticket"]))
                    with store.factory.begin() as db:
                        for call_id,owner in ((401,1),(402,2)):
                            db.add(TelephonyCall(id=call_id,business_id=201,pbx_id=101,
                                direction="inbound",status="ringing",asterisk_uniqueid="ci-in-%d"%call_id,
                                extension="100",assigned_user_id=owner,started_at=datetime.utcnow(),
                                extra_info={"channel":"Local/500@arc-ci-inbound-%d;1"%call_id}))
                    answer_path=call_path+"/401/answer"
                    answer={"session_id":third_sid,"request_id":str(uuid.uuid4())}
                    assert (await client.post(answer_path,headers=headers,json=answer)).status_code==403
                    with store.factory.begin() as db:
                        pbx_row=db.get(TelephonyPbxConnection,101)
                        pbx_row.settings={**pbx_row.settings,"arc_edge_inbound_enabled":True}
                    assert (await client.post(call_path+"/402/answer",headers=headers,json=answer)).status_code==404
                    assert (await client.post(answer_path,headers=headers,json=dict(answer,channel="spoof"))).status_code==400
                    accepted=await client.post(answer_path,headers=headers,json=answer)
                    assert accepted.status_code==200,accepted.text
                    answer_data=accepted.json()["data"]
                    assert not answer_data["ami_confirmed"] and answer_data["call"]["status"]=="ringing"
                    assert answer_data["call"]["answered_at"] is None
                    again=await client.post(answer_path,headers=headers,json=answer)
                    assert again.status_code==200 and again.json()["data"]["replayed"]
                    assert again.json()["data"]["command_id"]==answer_data["command_id"]
                    assert (await client.post(answer_path,headers=headers,json=dict(answer,request_id=str(uuid.uuid4())))).status_code==409
                    with store.factory() as db:
                        items=poll_commands(db,db.get(TelephonyPbxConnection,101))
                        assert len(items)==1 and items[0]["command_id"]==answer_data["command_id"]
                        assert items[0]["type"]=="softphone_bridge_in" and items[0]["uniqueid"]=="ci-in-401"
                        assert items[0]["channel"]=="Local/500@arc-ci-inbound-401;1"
                        assert "edge_key_id" not in items[0]
                        assert not poll_commands(db,db.get(TelephonyPbxConnection,101))
                    assert (await client.delete(create_path+"/"+third_sid,headers=headers)).status_code==200
                    assert (await client.post(create_path,headers=headers,json={})).status_code==409
                    with store.factory.begin() as db:
                        for cid in (401,402):
                            call=db.get(TelephonyCall,cid)
                            call.status="completed"
                            call.ended_at=datetime.utcnow()
                    with store.factory() as db:
                        ack_command(db,db.get(TelephonyPbxConnection,101),answer_data["command_id"],
                            {"accepted":True,"dispatch_state":"ami_confirmed"})
                    fourth=await client.post(create_path,headers=headers,json={})
                    assert fourth.status_code==200,fourth.text
                    fourth=fourth.json()["data"]
                    fourth_sid=fourth["session"]["session_id"]
                    await connect("/ws/telephony/softphone",dict(client_auth,session_id=fourth_sid,
                        media_ticket=fourth["media_ticket"]))
                    assert (await client.post(answer_path,headers=headers,json={"session_id":fourth_sid,
                        "request_id":str(uuid.uuid4())})).status_code==409
                    with store.factory.begin() as db:
                        db.add(TelephonyCall(id=403,business_id=201,pbx_id=101,direction="inbound",
                            status="ringing",asterisk_uniqueid="ci-in-403",extension="100",assigned_user_id=1,
                            started_at=datetime.utcnow(),extra_info={"channel":"Local/500@arc-ci-inbound-403;1"}))
                    pending=await client.post(call_path+"/403/answer",headers=headers,json={"session_id":fourth_sid,
                        "request_id":str(uuid.uuid4())})
                    assert pending.status_code==200,pending.text
                    with store.factory.begin() as db:
                        row=db.get(TelephonyCall,403)
                        row.extra_info={**row.extra_info,"channel":"Local/changed;1"}
                    with store.factory() as db:
                        assert not poll_commands(db,db.get(TelephonyPbxConnection,101))
                        cmd=db.query(TelephonyCommand).filter_by(command_id=pending.json()["data"]["command_id"]).one()
                        assert cmd.status=="failed" and cmd.result_payload["dispatch_state"]=="edge_authorization_denied"
                    assert (await client.delete(create_path+"/"+fourth_sid,headers=headers)).status_code==200
                    print("ARC_EDGE_INBOUND_CI verified assigned owner, exact replay, one poll, no early answer and changed-leg denial",flush=True)
                    # Isolate idle recovery from the deliberately unresolved
                    # call fixtures above. A live call blocks replacement.
                    assert (await client.post(create_path,headers=headers,json={})).status_code==409
                    with store.factory.begin() as db:
                        call=db.get(TelephonyCall,403)
                        call.status="failed"
                        call.ended_at=datetime.utcnow()
                    idle=await client.post(create_path,headers=headers,json={})
                    assert idle.status_code==200,idle.text
                    idle=idle.json()["data"]
                    idle_sid=idle["session"]["session_id"]
                    idle_in,_=await connect("/ws/telephony/softphone",dict(client_auth,
                        session_id=idle_sid,media_ticket=idle["media_ticket"]))
                    with store.factory.begin() as db:
                        db.add(TelephonyCall(id=404,business_id=201,pbx_id=101,direction="inbound",
                            status="ringing",asterisk_uniqueid="ci-recovery-ring",extension="100",
                            assigned_user_id=1,started_at=datetime.utcnow()))
                    assert (await client.post(create_path,headers=headers,json={"recover_from":idle_sid})).status_code==409
                    idle_in.put_nowait({"type":"websocket.disconnect","code":1000})
                    await until(lambda:hub.get_client(idle_sid) is None)
                    def ended_idle():
                        with store.factory() as db:
                            row=db.query(TelephonySoftphoneSession).filter_by(session_id=idle_sid).one()
                            return row.state=="ended" and row.end_reason=="ws_disconnect"
                    await until(ended_idle)
                    await connect("/ws/telephony/softphone",dict(client_auth,
                        session_id=idle_sid,media_ticket=idle["media_ticket"]),valid=False)
                    assert (await client.post(create_path,headers=headers,json={"recover_from":idle_sid})).status_code==409
                    assert (await client.post(create_path,headers=headers,json={})).status_code==409
                    with store.factory.begin() as db:
                        for call in db.query(TelephonyCall).filter_by(business_id=201,pbx_id=101).all():
                            call.status="completed"
                            call.ended_at=datetime.utcnow()
                    recovered=await client.post(create_path,headers=headers,json={"recover_from":idle_sid})
                    assert recovered.status_code==200,recovered.text
                    fresh=recovered.json()["data"]
                    fresh_sid=fresh["session"]["session_id"]
                    assert fresh_sid!=idle_sid and fresh["media_ticket"]!=idle["media_ticket"]
                    assert fresh["session"]["client_info"]["edge_recovered_from"]==idle_sid
                    fresh_in,_=await connect("/ws/telephony/softphone",dict(client_auth,
                        session_id=fresh_sid,media_ticket=fresh["media_ticket"]))
                    assert (await client.post(create_path,headers=headers,json={
                        "recover_from":fresh_sid,"session_owner":"android_background"})).status_code==409
                    assert (await client.delete(create_path+"/"+fresh_sid,headers=headers)).status_code==200
                    assert hub.get_client(fresh_sid) is None
                    assert (await client.post(create_path,headers=headers,json={"recover_from":fresh_sid})).status_code==409
                    ownership={"recover_from":fresh_sid,"session_owner":"android_background"}
                    assert (await client.post(create_path,headers=headers,json=ownership)).status_code==403
                    with store.factory.begin() as db:
                        row=db.get(TelephonyPbxConnection,101)
                        row.settings={**row.settings,"arc_edge_android_background_enabled":True}
                    assert (await client.post(create_path,headers=headers,json={"session_owner":"android_background"})).status_code==403
                    background=await client.post(create_path,headers=headers,json=ownership)
                    assert background.status_code==200,background.text
                    bg=background.json()["data"]
                    bg_sid=bg["session"]["session_id"]
                    assert bg_sid!=fresh_sid and bg["media_ticket"]!=fresh["media_ticket"]
                    assert bg["session"]["client_info"]["edge_session_owner"]=="android_background"
                    bg_auth=dict(client_auth,session_id=bg_sid,media_ticket=bg["media_ticket"])
                    await connect("/ws/telephony/softphone",bg_auth,valid=False)
                    bg_in,bg_out=await connect("/ws/telephony/softphone",dict(bg_auth,session_owner="android_background"))
                    assert hub.get_client(bg_sid).session_owner=="android_background"
                    assert bg_sid not in registry._connector[0].online_agents
                    assert await hub.ensure_bridge_active(session_id=bg_sid,call_id=301) is None
                    with pytest.raises(RuntimeError):
                        await hub.start_bridge(session_id=bg_sid,call_id=301,direction="outbound")
                    assert (await client.post(call_path,headers=headers,json={"session_id":bg_sid,
                        "destination":"100","request_id":str(uuid.uuid4())})).status_code==403
                    assert (await client.post(create_path+"/"+bg_sid+"/heartbeat",headers=headers,json={})).status_code==200
                    assert (await client.post(create_path,headers=headers,json={})).status_code==409
                    assert (await client.delete(create_path+"/"+bg_sid,headers=headers)).status_code==200
                    assert hub.get_client(bg_sid) is None
                    assert (await client.post(create_path,headers=headers,json=ownership)).status_code==409
                    assert (await client.post(create_path,headers=headers,json={
                        "recover_from":bg_sid,"session_owner":"android_background"})).status_code==409
                    back=await client.post(create_path,headers=headers,json={"recover_from":bg_sid})
                    assert back.status_code==200,back.text
                    fg=back.json()["data"]
                    assert fg["session"]["session_id"]!=bg_sid
                    await connect("/ws/telephony/softphone",dict(client_auth,
                        session_id=fg["session"]["session_id"],media_ticket=fg["media_ticket"]))
                    assert (await client.delete(create_path+"/"+fg["session"]["session_id"],headers=headers)).status_code==200
                    print("ARC_EDGE_ANDROID_OWNER_CI fresh owner generations, no call dispatch or PCM in background",flush=True)
                    assert (await client.post(create_path,headers=headers,json={"recover_from":idle_sid})).status_code==409
                    print("ARC_EDGE_IDLE_RECOVERY_CI fresh generation, old ticket denied, live call and replay denied",flush=True)
            with store.factory.begin() as db:
                db.get(ApiKey,91).revoked_at = datetime.utcnow()
            await until(lambda:sid not in runtime.client_router._bindings)
            assert not await redis.exists(handle.fence.key)
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app,client=("127.0.0.1",12345)),
                    base_url="https://127.0.0.1") as client:
                assert (await client.get(path,params={"session_id":sid},headers=headers)).status_code==403
            peer.send(json.dumps(data).encode("ascii"))
            await asyncio.sleep(.05)
            assert not runtime._handles or not runtime._current(handle.fence.value)
            print("ARC_PRIVATE_AUTH_JOIN verified real handlers, delayed bridge.active, DB revocation and replay denial",flush=True)
            # Disconnect the real handlers before lifespan tears down registry.
            for task,incoming in tasks:
                if not task.done():
                    incoming.put_nowait({"type":"websocket.disconnect","code":1000})
            await asyncio.wait_for(asyncio.gather(*(t for t,_ in tasks)),5)
    finally:
        peer.close()
        if evidence_task:
            await asyncio.wait_for(evidence_task,5)
        else:
            local.close()
        for task,_ in tasks:
            if not task.done():
                task.cancel()
        await asyncio.gather(*(t for t,_ in tasks),return_exceptions=True)
        await runtime.close()
        await redis.aclose()


@pytest.mark.skipif(os.getenv("ARC_REDIS_TLS_CI") != "1", reason="disposable TLS Redis only")
@pytest.mark.parametrize("direction",["inbound","outbound"])
@pytest.mark.parametrize("operation",["dtmf","hangup","hangup_revoked"])
def test_edge_dtmf_reservation_and_poll_current_fence(store,monkeypatch,direction,operation):
    import asyncio
    from adapters.db.models.api_key import ApiKey
    from adapters.db.models.user import User
    from adapters.db.models.telephony import (TelephonyCall,TelephonyPbxConnection,
        TelephonySoftphoneSession,TelephonyExtension,TelephonyUserExtension)
    from app.core.security import hash_api_key
    from app.services.telephony import gateway_authorization as auth
    from app.services.telephony.gateway_dtmf_control import enqueue_dtmf
    from app.services.telephony.gateway_lifecycle import BridgeObservation
    from app.services.telephony.gateway_grants import BridgeGrantStore
    from tests.test_arc_media_gateway import ready_client

    sid,bid,audio=[str(uuid.uuid4()) for _ in range(3)]
    observation=BridgeObservation(201,101,sid,301,1,bid,audio)
    fence=observation.new_fence()
    key,ticket,token=[hash_api_key(x) for x in ("ci-key","ci-ticket","ci-connector")]
    channel,uniqueid="PJSIP/ci-0001","ci-inbound"
    answer_id=str(uuid.uuid4())
    with store.engine.begin() as conn:
        conn.execute(sa.text(f"CREATE SEQUENCE {store.schema}.ci_dtmf_seq START 1000"))
        conn.execute(sa.text(f"ALTER TABLE {store.schema}.telephony_commands ALTER COLUMN id SET DEFAULT nextval('{store.schema}.ci_dtmf_seq'::regclass)"))
    with store.factory.begin() as db:
        db.add_all([
            User(id=1,password_hash="synthetic-not-a-password",referral_code="ci-dtmf",app_permissions={}),
            ApiKey(id=91,user_id=1,key_type="session",key_hash=key),
            TelephonyPbxConnection(id=101,business_id=201,name="synthetic",is_active=True,
                connector_token_hash=token,settings={"arc_edge_dtmf_enabled":True}),
            TelephonyExtension(id=11,business_id=201,pbx_id=101,extension="100",is_active=True),
            TelephonyUserExtension(id=12,business_id=201,pbx_id=101,user_id=1,
                extension_id=11,endpoint_mode="relay",is_primary=True),
            TelephonyCall(id=301,business_id=201,pbx_id=101,direction="inbound",
                status="answered",asterisk_uniqueid=uniqueid,extension="100",assigned_user_id=1,
                extra_info={"channel":channel,"session_id":sid,"audiosocket_uuid":audio,
                    "edge_inbound_command_id":answer_id}),
            TelephonySoftphoneSession(id=1,session_id=sid,business_id=201,pbx_id=101,
                user_id=1,extension="100",mode="relay",state="in_call",call_id=301,
                media_ticket_hash=ticket,media_edge_node="ci-node",connector_tunnel_id="ci-tunnel",
                expires_at=datetime.utcnow()+timedelta(minutes=2)),
            TelephonyCommand(id=1,business_id=201,pbx_id=101,command_id=answer_id,
                command_type="softphone_bridge_in",status="acked",created_by_user_id=1,call_id=301,
                payload={"edge_control_version":1,"edge_key_id":91,"call_id":301,
                    "session_id":sid,"audiosocket_uuid":audio,
                    "channel":channel,"uniqueid":uniqueid},result_payload={"dispatch_state":"ami_confirmed"},
                created_at=datetime.utcnow()),
        ])
    if direction=="outbound":
        with store.factory.begin() as db:
            row=db.get(TelephonyCall,301)
            row.direction="outbound"
            row.to_number_raw="100"
            row.extra_info={"session_id":sid,"audiosocket_uuid":audio,
                "edge_outbound_command_id":answer_id,"dest_channel":"PJSIP/not-authoritative"}
            original=db.get(TelephonyCommand,1)
            original.command_type="softphone_bridge_out"
            original.payload={"edge_control_version":1,"edge_key_id":91,
                "session_id":sid,"audiosocket_uuid":audio,"call_id":301,
                "extension":"100","destination":"100","context":"arc-direct",
                "audiosocket_host":"127.0.0.1","audiosocket_port":9092,"timeout_ms":30000}
            db.get(TelephonyUserExtension,12).can_click_to_call=True
            db.get(TelephonyPbxConnection,101).settings={"arc_edge_dtmf_enabled":True,
                "arc_edge_outbound_enabled":True,"arc_edge_outbound_context":"arc-direct"}
    # Substitute licensing/membership fixtures only. All scoped credential,
    # session, call, extension, original answer and queue rows are real.
    monkeypatch.setattr(auth,"check_telephony_plugin_active",lambda db,business: business==201)
    monkeypatch.setattr(auth,"has_telephony_perm",lambda ctx,db,business,action: action=="softphone")
    import app.core.auth_dependency as auth_dep
    monkeypatch.setattr(auth_dep,"_user_can_access_business",lambda db,user,business:(user,business)==(1,201))

    def enqueue(payload):
        return enqueue_dtmf(store.factory,201,101,"ci-key","ci-node","ci-tunnel",token,
            (1,91,key,ticket),payload,call_id=301,observation=observation,fence=fence,bridge_busy=True)

    async def scenario():
        redis=await ready_client()
        grants=BridgeGrantStore(redis)
        try:
            assert await grants.claim(fence,ttl_ms=15000)
            if operation!="dtmf":
                from app.services.telephony.gateway_hangup_control import enqueue_hangup
                request={"session_id":sid,"request_id":str(uuid.uuid4())}
                def hang(payload):
                    return enqueue_hangup(store.factory,201,101,"ci-key","ci-node","ci-tunnel",token,
                        (1,91,key,ticket),payload,call_id=301,observation=observation,fence=fence,bridge_busy=True)
                assert hang(request)[0]==403
                with store.factory.begin() as db:
                    pbx=db.get(TelephonyPbxConnection,101)
                    pbx.settings={**pbx.settings,"arc_edge_hangup_enabled":True,
                        "arc_edge_dtmf_outbound_enabled":True,"arc_edge_dtmf_outbound_context":"arc-direct"}
                code,value=hang(request)
                assert code==200 and not value["call_end_confirmed"] and not value["ami_confirmed"]
                cid=value["command_id"]
                from app.services.telephony.gateway_hangup_control import read_hangup_status,build_hangup_status_route
                def read(key="ci-key",session=sid,rid=request["request_id"],call=301):
                    return read_hangup_status(store.factory,201,101,key,call,session,rid)
                status=read()[1]
                assert status["dispatch_status"]=="pending" and not status["call_end_confirmed"]
                assert read(key="wrong")[0]==403
                assert read(session=str(uuid.uuid4()))[0]==404
                assert read(rid=str(uuid.uuid4()))[0]==404
                assert read(call=302)[0]==404
                import httpx
                from starlette.applications import Starlette
                from types import SimpleNamespace
                app=Starlette(routes=[build_hangup_status_route(SimpleNamespace(
                    scope=(201,101),applies=lambda b,p:(b,p)==(201,101),session_factory=store.factory))])
                path=f"/api/v1/telephony/business/201/softphone/calls/301/hangup-status/{request['request_id']}"
                async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="https://ci.invalid") as client:
                    headers={"Authorization":"ApiKey ci-key"}
                    response=await client.get(path,params={"session_id":sid},headers=headers)
                    assert response.status_code==200 and response.headers["cache-control"]=="no-store"
                    assert response.json()["data"]["command_id"]==cid
                    assert (await client.get(path,params=[("session_id",sid),("session_id",sid)],headers=headers)).status_code==400
                    assert (await client.get(path.replace("/201/","/202/"),params={"session_id":sid},headers=headers)).status_code==404
                assert hang(request)[1]["command_id"]==cid and hang(request)[1]["replayed"]
                assert hang(dict(request,request_id=str(uuid.uuid4())))[0]==409
                assert enqueue(dict(request,request_id=str(uuid.uuid4()),digit="5"))[0]==409
                if operation=="hangup_revoked":
                    with store.factory.begin() as db:
                        db.get(TelephonySoftphoneSession,1).media_ticket_hash=hash_api_key("rotated-ticket")
                with store.factory() as db:
                    pbx=db.get(TelephonyPbxConnection,101)
                    items=poll_commands(db,pbx)
                    if operation=="hangup_revoked":
                        assert not items
                        assert db.query(TelephonyCommand).filter_by(command_id=cid).one().status=="failed"
                        assert read()[1]["dispatch_status"]=="failed"
                        return
                    assert items==[{"type":"softphone_edge_hangup","command_id":cid,
                        "session_id":sid,"call_id":301,"bridge_id":bid,"audiosocket_uuid":audio,
                        "source_command_id":answer_id,"hangup_direction":direction}]
                    assert not poll_commands(db,pbx)
                    ack_command(db,pbx,cid,{"accepted":True,"dispatch_state":"ami_confirmed"})
                    assert db.get(TelephonyCall,301).status=="answered"
                assert hang(request)[1]["ami_confirmed"] and not hang(request)[1]["call_end_confirmed"]
                status=read()[1]
                assert status["ami_confirmed"] and not status["call_end_recorded"] and not status["call_end_confirmed"]
                # Read remains available after terminal media/DB transitions;
                # no mutation or inference of physical completion.
                with store.factory.begin() as db:
                    row=db.get(TelephonyCall,301)
                    row.status="completed"
                    row.ended_at=datetime.utcnow()
                    session=db.get(TelephonySoftphoneSession,1)
                    session.state="ended"
                    session.ended_at=datetime.utcnow()
                status=read()[1]
                assert status["call_end_recorded"] and status["session_ended"] and not status["call_end_confirmed"]
                with store.factory() as db:
                    assert db.get(TelephonyCall,301).status=="completed"
                return
            request={"session_id":sid,"request_id":str(uuid.uuid4()),"digit":"5"}
            if direction=="outbound":
                assert enqueue(request)[0]==409
                with store.factory.begin() as db:
                    pbx=db.get(TelephonyPbxConnection,101)
                    pbx.settings={**pbx.settings,"arc_edge_dtmf_outbound_enabled":True,
                        "arc_edge_dtmf_outbound_context":"wrong"}
                assert enqueue(request)[0]==409
                with store.factory.begin() as db:
                    pbx=db.get(TelephonyPbxConnection,101)
                    pbx.settings={**pbx.settings,"arc_edge_dtmf_outbound_context":"arc-direct"}
            # Source metadata must retain the exact typed identity in both
            # directions, not merely match the surrounding command row.
            with store.factory() as db:
                original=dict(db.get(TelephonyCommand,1).payload)
            for field,bad in (("edge_control_version",True),("edge_key_id",92),
                              ("edge_key_id",91.0),("call_id",302),("call_id",301.0)):
                with store.factory.begin() as db:
                    # Python considers True == 1 and 91.0 == 91. Force
                    # SQLAlchemy to persist the intentionally different JSON
                    # type, rather than silently skipping an equal-value update.
                    from sqlalchemy.orm.attributes import flag_modified
                    source=db.get(TelephonyCommand,1)
                    source.payload={**original,field:bad}
                    flag_modified(source,"payload")
                with store.factory() as db:
                    persisted=db.get(TelephonyCommand,1).payload[field]
                    assert type(persisted) is type(bad) and persisted==bad, field
                assert enqueue(request)[0]==409, field
            with store.factory.begin() as db:
                source=db.get(TelephonyCommand,1)
                source.payload=original
                flag_modified(source,"payload")
            with store.factory() as db:
                restored=db.get(TelephonyCommand,1).payload
                assert all(type(restored[k]) is type(original[k]) and restored[k]==original[k]
                           for k in original)
            # Recheck the same source binding at poll, after a reservation.
            code,blocked=enqueue(dict(request,request_id=str(uuid.uuid4())))
            assert code==200
            with store.factory.begin() as db:
                db.get(TelephonyCommand,1).payload={**original,"edge_key_id":92}
            with store.factory() as db:
                assert not poll_commands(db,db.get(TelephonyPbxConnection,101))
                denied=db.query(TelephonyCommand).filter_by(command_id=blocked["command_id"]).one()
                assert denied.status=="failed"
                assert denied.result_payload["dispatch_state"]=="edge_authorization_denied"
            with store.factory.begin() as db:
                db.get(TelephonyCommand,1).payload=original
            code,value=enqueue(request)
            assert code==200 and not value["replayed"] and not value["ami_confirmed"]
            cid=value["command_id"]
            code,replay=enqueue(request)
            assert code==200 and replay["replayed"] and replay["command_id"]==cid
            assert enqueue(dict(request,digit="6"))[0]==409
            assert enqueue(dict(request,request_id=str(uuid.uuid4())))[0]==409
            with store.factory() as db:
                pbx=db.get(TelephonyPbxConnection,101)
                items=poll_commands(db,pbx)
                assert len(items)==1 and items[0]["command_id"]==cid
                assert items[0]["bridge_id"]==bid
                if direction=="inbound":
                    assert items[0]["channel"]==channel
                else:
                    assert items[0]["dtmf_direction"]=="outbound" and items[0]["source_command_id"]==answer_id
                    assert "channel" not in items[0] and "uniqueid" not in items[0]
                assert items[0]["digit"]=="5" and not any(k.startswith("edge_") for k in items[0])
                assert not poll_commands(db,pbx)
                ack_command(db,pbx,cid,{"accepted":True,"dispatch_state":"ami_confirmed"})
            assert enqueue(request)[1]["ami_confirmed"]
            if direction=="outbound":
                # Revoke opt-in after reservation, before poll.
                code,blocked=enqueue(dict(request,request_id=str(uuid.uuid4()),digit="7"))
                assert code==200
                with store.factory.begin() as db:
                    pbx=db.get(TelephonyPbxConnection,101)
                    pbx.settings={**pbx.settings,"arc_edge_dtmf_outbound_enabled":False}
                with store.factory() as db:
                    assert not poll_commands(db,db.get(TelephonyPbxConnection,101))
                    assert db.query(TelephonyCommand).filter_by(command_id=blocked["command_id"]).one().status=="failed"
                with store.factory.begin() as db:
                    pbx=db.get(TelephonyPbxConnection,101)
                    pbx.settings={**pbx.settings,"arc_edge_dtmf_outbound_enabled":True}
                # Even a modified persisted command must not specify a channel.
                code,blocked=enqueue(dict(request,request_id=str(uuid.uuid4()),digit="8"))
                assert code==200
                with store.factory.begin() as db:
                    row=db.query(TelephonyCommand).filter_by(command_id=blocked["command_id"]).one()
                    row.payload={**row.payload,"channel":"PJSIP/injected"}
                with store.factory() as db:
                    assert not poll_commands(db,db.get(TelephonyPbxConnection,101))
                    assert db.query(TelephonyCommand).filter_by(command_id=blocked["command_id"]).one().status=="failed"
            code,value=enqueue(dict(request,request_id=str(uuid.uuid4()),digit="6"))
            assert code==200
            assert await grants.revoke(fence)
            replacement=observation.new_fence()
            assert await grants.claim(replacement,ttl_ms=15000)
            try:
                with store.factory() as db:
                    assert not poll_commands(db,db.get(TelephonyPbxConnection,101))
                    denied=db.query(TelephonyCommand).filter_by(command_id=value["command_id"]).one()
                    assert denied.status=="failed"
                    assert denied.result_payload["dispatch_state"]=="edge_authorization_denied"
            finally:
                await grants.revoke(replacement)
        finally:
            await grants.revoke(fence)
            await redis.aclose()
    asyncio.run(scenario())

@pytest.mark.skipif(os.getenv("ARC_REDIS_TLS_CI") != "1", reason="disposable TLS Redis only")
@pytest.mark.parametrize("session_count",[2,4])
def test_concurrent_dtmf_two_sessions_selective_fence_revocation(store,monkeypatch,session_count):
    """Independent synthetic calls share a PBX/tunnel, never a DTMF identity."""
    import asyncio
    import json
    import time
    from adapters.db.models.api_key import ApiKey
    from adapters.db.models.user import User
    from adapters.db.models.telephony import (TelephonyCall,TelephonyPbxConnection,
        TelephonySoftphoneSession,TelephonyExtension,TelephonyUserExtension)
    from app.core.security import hash_api_key
    from app.services.telephony import gateway_authorization as auth
    from app.services.telephony.gateway_dtmf_control import enqueue_dtmf
    from app.services.telephony.gateway_lifecycle import BridgeObservation
    from app.services.telephony.gateway_grants import BridgeGrantStore
    from tests.test_arc_media_gateway import ready_client
    import app.core.auth_dependency as auth_dep

    token=hash_api_key("ci-shared-connector")
    observations=[BridgeObservation(201,101,str(uuid.uuid4()),301+i,1+i,
        str(uuid.uuid4()),str(uuid.uuid4())) for i in range(session_count)]
    fences=[obs.new_fence() for obs in observations]
    keys=["ci-dtmf-key-"+str(i+1) for i in range(session_count)]
    tickets=[hash_api_key("ci-dtmf-ticket-"+str(i)) for i in range(session_count)]
    channels=[f"PJSIP/ci-{i+1:04d}" for i in range(session_count)]
    now=datetime.utcnow()
    with store.engine.begin() as conn:
        conn.execute(sa.text(f"CREATE SEQUENCE {store.schema}.ci_dtmf_seq START 1000"))
        conn.execute(sa.text(f"ALTER TABLE {store.schema}.telephony_commands ALTER COLUMN id SET DEFAULT nextval('{store.schema}.ci_dtmf_seq'::regclass)"))
    with store.factory.begin() as db:
        db.add(TelephonyPbxConnection(id=101,business_id=201,name="synthetic",
            is_active=True,connector_token_hash=token,settings={"arc_edge_dtmf_enabled":True}))
        for i,obs in enumerate(observations):
            uid,kid,call_id=1+i,91+i,301+i
            ext=str(100+i)
            source=str(uuid.uuid4())
            uniqueid="ci-dtmf-inbound-"+str(i)
            db.add_all([
                User(id=uid,password_hash="synthetic-not-a-password",
                    referral_code="ci-dtmf-"+str(i),app_permissions={}),
                ApiKey(id=kid,user_id=uid,key_type="session",key_hash=hash_api_key(keys[i])),
                TelephonyExtension(id=11+i,business_id=201,pbx_id=101,extension=ext,is_active=True),
                TelephonyUserExtension(id=21+i,business_id=201,pbx_id=101,user_id=uid,
                    extension_id=11+i,endpoint_mode="relay",is_primary=True),
                TelephonyCall(id=call_id,business_id=201,pbx_id=101,direction="inbound",
                    status="answered",asterisk_uniqueid=uniqueid,extension=ext,assigned_user_id=uid,
                    extra_info={"channel":channels[i],"session_id":obs.session_id,
                        "audiosocket_uuid":obs.audio_uuid,"edge_inbound_command_id":source}),
                TelephonySoftphoneSession(id=1+i,session_id=obs.session_id,business_id=201,
                    pbx_id=101,user_id=uid,extension=ext,mode="relay",state="in_call",call_id=call_id,
                    media_ticket_hash=tickets[i],media_edge_node="ci-node",connector_tunnel_id="ci-tunnel",
                    expires_at=now+timedelta(minutes=2)),
                TelephonyCommand(id=1+i,business_id=201,pbx_id=101,command_id=source,
                    command_type="softphone_bridge_in",status="acked",created_by_user_id=uid,call_id=call_id,
                    payload={"edge_control_version":1,"edge_key_id":kid,"call_id":call_id,
                        "session_id":obs.session_id,"audiosocket_uuid":obs.audio_uuid,
                        "channel":channels[i],"uniqueid":uniqueid},
                    result_payload={"dispatch_state":"ami_confirmed"},created_at=now),
            ])
    monkeypatch.setattr(auth,"check_telephony_plugin_active",lambda db,business:business==201)
    monkeypatch.setattr(auth,"has_telephony_perm",lambda ctx,db,business,action:action=="softphone")
    monkeypatch.setattr(auth_dep,"_user_can_access_business",lambda db,user,business:
        1<=user<=session_count and business==201)

    def enqueue(i,request_id,*,target=None):
        j=i if target is None else target
        obs=observations[j]
        return enqueue_dtmf(store.factory,201,101,keys[i],"ci-node","ci-tunnel",token,
            (1+i,91+i,hash_api_key(keys[i]),tickets[i]),
            {"session_id":obs.session_id,"request_id":request_id,"digit":str(5+i)},
            call_id=301+j,observation=obs,fence=fences[j],bridge_busy=True)

    def poll(limit=10):
        with store.factory() as db:
            return poll_commands(db,db.get(TelephonyPbxConnection,101),limit=limit)

    async def scenario():
        redis=await ready_client()
        grants=BridgeGrantStore(redis)
        try:
            for fence in fences:
                assert await grants.claim(fence,ttl_ms=30000)
            assert enqueue(0,str(uuid.uuid4()),target=1)[0]==409
            assert enqueue(1,str(uuid.uuid4()),target=0)[0]==409
            shared_request=str(uuid.uuid4())
            barrier=Barrier(session_count)
            def reserve(i):
                barrier.wait(timeout=5)
                started=time.monotonic_ns()
                result=enqueue(i,shared_request)
                finished=time.monotonic_ns()
                return result,started,finished
            reservations=await asyncio.gather(*(asyncio.to_thread(reserve,i) for i in range(session_count)))
            results=[result for result,_,_ in reservations]
            assert all(code==200 and not value["replayed"] for code,value in results)
            ids=[value["command_id"] for _,value in results]
            assert len(set(ids))==session_count
            # A burst against one occupied call must not accumulate queue rows
            # or delay the other call behind extra accepted digits.
            for _ in range(8):
                assert enqueue(0,str(uuid.uuid4()))[0]==409
            with store.factory() as db:
                pending=db.query(TelephonyCommand).filter_by(
                    command_type="softphone_dtmf",status="pending").all()
                assert {row.command_id for row in pending}==set(ids)
            def timed_poll():
                started=time.monotonic_ns()
                batch=poll(1)
                finished=time.monotonic_ns()
                return batch,started,finished
            polls=await asyncio.gather(*(asyncio.to_thread(timed_poll) for _ in range(session_count)))
            batches=[batch for batch,_,_ in polls]
            dispatched={row["command_id"]:row for batch in batches for row in batch}
            assert sum(map(len,batches))==session_count and set(dispatched)==set(ids)
            for i,cid in enumerate(ids):
                row=dispatched[cid]
                obs=observations[i]
                assert (row["call_id"],row["session_id"],row["bridge_id"],
                    row["audiosocket_uuid"],row["channel"],row["digit"])==(
                    301+i,obs.session_id,obs.bridge_id,obs.audio_uuid,channels[i],str(5+i))
            # Measure local control-plane durations only. No PBX effect, HTTP
            # network latency, or audio transport is measured by this fixture.
            finished_by_id={row["command_id"]:finished for batch,_,finished in polls for row in batch}
            enqueue_ms=[(finished-started)/1e6 for _,started,finished in reservations]
            poll_ms=[(finished-started)/1e6 for _,started,finished in polls]
            reservation_to_dispatch_ms=[(finished_by_id[cid]-reservations[i][2])/1e6
                for i,cid in enumerate(ids)]
            assert all(x>=0 for x in enqueue_ms+poll_ms+reservation_to_dispatch_ms)
            metrics={"schema_version":1,"sessions":session_count,"poll_limit":1,
                "enqueue_ms":[round(x,3) for x in enqueue_ms],
                "poll_ms":[round(x,3) for x in poll_ms],
                "reservation_to_dispatch_ms":[round(x,3) for x in reservation_to_dispatch_ms]}
            # The workflow persists only aggregate synthetic measurements,
            # not identifiers or credentials. No arbitrary performance SLA.
            output=os.getenv("ARC_DTMF_BENCHMARK_JSONL")
            if output:
                with open(output,"a",encoding="utf-8") as handle:
                    handle.write(json.dumps(metrics,sort_keys=True)+"\n")
            # A remains sent with uncertain delivery. B may acknowledge and
            # enqueue a new digit without waiting for A's terminal result.
            assert enqueue(0,str(uuid.uuid4()))[0]==409
            with store.factory() as db:
                for cid in ids[1:]:
                    ack_command(db,db.get(TelephonyPbxConnection,101),cid,
                        {"accepted":True,"dispatch_state":"ami_confirmed"})
            code,next_b=enqueue(1,str(uuid.uuid4()))
            assert code==200 and not next_b["replayed"]
            rows=poll(1)
            assert len(rows)==1 and rows[0]["command_id"]==next_b["command_id"]
            assert rows[0]["session_id"]==observations[1].session_id
            assert enqueue(0,str(uuid.uuid4()))[0]==409
            with store.factory() as db:
                assert db.query(TelephonyCommand).filter_by(command_id=ids[0]).one().status=="sent"
                for cid in (next_b["command_id"],ids[0]):
                    ack_command(db,db.get(TelephonyPbxConnection,101),cid,
                        {"accepted":True,"dispatch_state":"ami_confirmed"})
            assert not poll()
            # An expired unsent digit cannot transit or prevent a fresh
            # reservation. An uncertain sent digit cannot be replaced merely
            # because its reservation deadline elapsed.
            expired_request=str(uuid.uuid4())
            code,expired=enqueue(0,expired_request)
            assert code==200
            with store.factory.begin() as db:
                old=db.query(TelephonyCommand).filter_by(command_id=expired["command_id"]).one()
                old.expires_at=datetime.utcnow()-timedelta(seconds=1)
            assert not poll()
            code,replacement=enqueue(0,str(uuid.uuid4()))
            assert code==200 and replacement["command_id"]!=expired["command_id"]
            rows=poll(1)
            assert len(rows)==1 and rows[0]["command_id"]==replacement["command_id"]
            with store.factory.begin() as db:
                sent=db.query(TelephonyCommand).filter_by(command_id=replacement["command_id"]).one()
                sent.expires_at=datetime.utcnow()-timedelta(seconds=1)
            assert enqueue(0,str(uuid.uuid4()))[0]==409
            assert not poll()
            with store.factory() as db:
                ack_command(db,db.get(TelephonyPbxConnection,101),replacement["command_id"],
                    {"accepted":True,"dispatch_state":"ami_confirmed"})
            # Inject a Redis client transport error at the synchronous fence
            # read only; the underlying disposable TLS primary remains live.
            # A failed authorization is terminal, never retried automatically.
            from redis import Redis
            from redis.exceptions import ConnectionError
            failed_request=str(uuid.uuid4())
            code,failed=enqueue(0,failed_request)
            assert code==200
            def unavailable(*args,**kwargs):
                raise ConnectionError("synthetic fence-read outage")
            with monkeypatch.context() as fault:
                fault.setattr(Redis,"eval",unavailable)
                assert not poll()
            with store.factory() as db:
                denied=db.query(TelephonyCommand).filter_by(command_id=failed["command_id"]).one()
                assert denied.status=="failed"
                assert denied.result_payload["dispatch_state"]=="edge_authorization_denied"
            code,replay=enqueue(0,failed_request)
            assert code==200 and replay["replayed"] and replay["command_status"]=="failed"
            assert replay["command_id"]==failed["command_id"] and not poll()
            # Restore the real TLS read path and require a distinct request.
            code,recovered=enqueue(0,str(uuid.uuid4()))
            assert code==200 and recovered["command_id"]!=failed["command_id"]
            rows=poll(1)
            assert len(rows)==1 and rows[0]["command_id"]==recovered["command_id"]
            with store.factory() as db:
                ack_command(db,db.get(TelephonyPbxConnection,101),recovered["command_id"],
                    {"accepted":True,"dispatch_state":"ami_confirmed"})
            assert not poll()
            # New requests on all sessions, then revoke only the first fence.
            results=[enqueue(i,str(uuid.uuid4())) for i in range(session_count)]
            assert all(code==200 for code,_ in results)
            denied_id,*live_ids=[value["command_id"] for _,value in results]
            assert await grants.revoke(fences[0])
            rows=poll()
            assert len(rows)==session_count-1
            assert {r["command_id"] for r in rows}==set(live_ids)
            assert {r["session_id"] for r in rows}=={o.session_id for o in observations[1:]}
            with store.factory() as db:
                denied=db.query(TelephonyCommand).filter_by(command_id=denied_id).one()
                assert denied.status=="failed"
                assert denied.result_payload["dispatch_state"]=="edge_authorization_denied"
            assert not poll()
        finally:
            for fence in fences:
                await grants.revoke(fence)
            await redis.aclose()
    asyncio.run(scenario())
