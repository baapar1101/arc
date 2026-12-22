"""Opt-in persistence coverage against the isolated document-studio PostgreSQL database."""

import os
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from sqlalchemy import text

from adapters.api.v1.document_studio_designs import preserves_document_studio_text
from adapters.api.v1.report_templates import router
from adapters.db.models.activity_log import ActivityLog
from adapters.db.models.api_key import ApiKey
from adapters.db.models.business import Business, BusinessField, BusinessType
from adapters.db.models.business_permission import BusinessPermission
from adapters.db.models.currency import Currency
from adapters.db.models.report_template import ReportTemplate
from adapters.db.models.report_template_status_event import ReportTemplateStatusEvent
from adapters.db.models.system_setting import SystemSetting
from adapters.db.models.user import User
from adapters.db.models.warehouse import Warehouse
from adapters.db.session import Base, SessionLocal, engine
from app.core.error_handlers import register_error_handlers
from app.core.security import hash_api_key
from app.core.settings import get_settings
from app.core.smart_normalizer import smart_normalize_json

pytestmark = pytest.mark.skipif(
    os.environ.get("HESABIX_DOCUMENT_STUDIO_PG_TEST") != "1",
    reason="requires the isolated document-studio PostgreSQL fixture",
)

SCOPE = {"module_key": "invoices", "subtype": "detail"}
DESIGN = {
    "schema_version": 1,
    "nodes": [
        {"id": 0, "kind": "column", "children": [1]},
        {
            "id": 1,
            "kind": "rowReverse",
            "children": [2, 3],
            "gap": 16,
            "paint": {"paddingRight": 24, "borderBottom": 3, "borderBottomStyle": "double"},
            "overrides": {"mobile": {"layout": "column", "gap": 10}},
            "spacing": {"tablet": {"paddingRight": 12}, "mobile": {"paddingRight": 0}},
        },
        {
            "id": 2,
            "kind": "text",
            "text": "فاکتور ۲: {{invoice.code}} برای {{buyer.name}}",
            "paint": {"color": "#126f72"},
            "marks": [{"start": 0, "end": 6, "paint": {"weight": 700}}],
            "orders": {"mobile": -1},
        },
        {
            "id": 3,
            "kind": "table",
            "collection": "lines",
            "columns": ["lines[].line_total"],
            "table": {"styles": {
                "header": {"background": "#126f72"},
                "row-divider": {"borderBottom": 1, "borderBottomStyle": "dashed"},
            }},
            "formats": {"lines[].line_total": {"decimals": 2, "currency": True}},
        },
    ],
}


@pytest.fixture(scope="module")
def studio():
    settings = get_settings()
    assert (settings.db_host, settings.db_port, settings.db_name) == (
        "127.0.0.1",
        55493,
        "document_studio_phase3_validation",
    )
    with engine.connect() as conn:
        target = conn.execute(
            text("""
            SELECT current_database(), host(inet_server_addr()), inet_server_port(),
                   current_setting('server_version')
        """)
        ).one()
        assert target[:3] == (settings.db_name, settings.db_host, settings.db_port)
        print(f"PostgreSQL fixture {target}")
    Base.metadata.create_all(
        engine,
        tables=[
            model.__table__
            for model in (
                User,
                Currency,
                Business,
                Warehouse,
                BusinessPermission,
                ApiKey,
                ReportTemplate,
                ReportTemplateStatusEvent,
                SystemSetting,
                ActivityLog,
            )
        ],
    )
    tag = uuid4().hex[:12]
    tokens = {role: uuid4().hex for role in ("owner", "outsider", "viewer")}
    with SessionLocal.begin() as db:
        users = {}
        for role, token in tokens.items():
            user = User(
                email=f"{tag}-{role}@example.test",
                password_hash="synthetic",
                referral_code=uuid4().hex[:10],
            )
            db.add(user)
            db.flush()
            users[role] = user.id
            db.add(ApiKey(user_id=user.id, key_hash=hash_api_key(token), key_type="session"))
        businesses = []
        for role in ("owner", "outsider"):
            row = Business(
                name=f"Studio {tag} {role}",
                owner_id=users[role],
                business_type=BusinessType.SHOP,
                business_field=BusinessField.TRADING,
            )
            db.add(row)
            db.flush()
            businesses.append(row.id)
        first, second = businesses
        db.add_all(
            [
                BusinessPermission(
                    business_id=first,
                    user_id=users[role],
                    business_permissions={"join": True, "report_templates": {"view": True}},
                )
                for role in ("outsider", "viewer")
            ]
        )
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    register_error_handlers(app)

    @app.middleware("http")
    async def normalize_like_application(request: Request, call_next):
        if (
            request.method in {"POST", "PUT"}
            and request.headers.get("content-type", "").startswith("application/json")
            and not preserves_document_studio_text(request.url.path, "/api/v1")
        ):
            request._body = smart_normalize_json(await request.body())
        return await call_next(request)

    return app, first, second, tokens


def _client(studio, role, business=None):
    app, first, _, tokens = studio
    return TestClient(
        app,
        headers={
            "Authorization": f"ApiKey {tokens[role]}",
            "X-Business-ID": str(first if business is None else business),
            "Accept-Language": "fa",
        },
    )


def _path(business):
    return f"/api/v1/report-templates/business/{business}/document-studio/designs"


def _create(client, business, **values):
    return client.post(
        _path(business),
        params=SCOPE,
        json={
            "name": "فاکتور فروش ۳",
            "design": DESIGN,
            "request_id": str(uuid4()),
            **values,
        },
    )


def test_schema_exposes_catalog_without_changing_sample_or_business_access(studio):
    _, first, second, _ = studio
    owner = _client(studio, "owner")
    url = f"/api/v1/report-templates/business/{first}/schema"
    detail = owner.get(url, params=SCOPE).raise_for_status().json()
    assert detail["sample_context"]["buyer"] == {"name": "مشتری نمونه"}
    assert "buyer" in {key["name"] for key in detail["keys"]}
    fields = {field["id"]: field for field in detail["studio_fields"]}
    assert fields["buyer.address"]["title_fa"] == "آدرس خریدار"
    assert fields["payments[].total_amount"]["collection"] == "payments"

    receipt = owner.get(url, params={**SCOPE, "subtype": "receipt"}).raise_for_status().json()
    assert receipt["studio_fields"] == detail["studio_fields"]
    listing = owner.get(url, params={**SCOPE, "subtype": "list"}).raise_for_status().json()
    assert "buyer.address" not in {field["id"] for field in listing["studio_fields"]}
    assert _client(studio, "viewer").get(url, params=SCOPE).status_code == 200
    other_url = f"/api/v1/report-templates/business/{second}/schema"
    assert _client(studio, "owner").get(other_url, params=SCOPE).status_code == 403


def test_round_trip_scope_and_legacy_templates(studio):
    _, first, second, _ = studio
    owner = _client(studio, "owner")
    outsider = _client(studio, "outsider", second)
    viewer = _client(studio, "viewer")
    created = _create(owner, first).raise_for_status().json()
    design_id = created["id"]
    path = f"{_path(first)}/{design_id}"
    assert _client(studio, "owner").get(path, params=SCOPE).json() == created
    assert created["design"] == DESIGN
    assert created["name"] == "فاکتور فروش ۳"
    with SessionLocal() as db:
        row = db.get(ReportTemplate, design_id)
        assert (row.version, row.status, row.is_default) == (1, "draft", False)
        assert row.assets["document_studio_design"] == DESIGN

    update = {"name": "فاکتور فروش جدید", "design": DESIGN, "expected_version": 1}
    assert owner.get(path, params={**SCOPE, "subtype": "receipt"}).status_code == 404
    assert owner.put(path, params={**SCOPE, "subtype": "receipt"}, json=update).status_code == 404
    assert outsider.get(path, params=SCOPE).status_code == 403
    assert outsider.put(path, params=SCOPE, json=update).status_code == 403
    assert outsider.get(f"{_path(second)}/{design_id}", params=SCOPE).status_code == 404
    assert (
        outsider.put(f"{_path(second)}/{design_id}", params=SCOPE, json=update).status_code == 404
    )
    assert viewer.get(_path(first), params=SCOPE).status_code == 403
    assert viewer.put(path, params=SCOPE, json=update).status_code == 403
    assert owner.get(_path(first), params={**SCOPE, "subtype": "receipt"}).json() == {"items": []}

    saved = owner.put(path, params=SCOPE, json=update).raise_for_status().json()
    assert saved["id"] == design_id and saved["version"] == 2
    stale = owner.put(path, params=SCOPE, json={**update, "name": "stale"})
    assert stale.status_code == 409
    assert _client(studio, "owner").get(path, params=SCOPE).json() == saved

    legacy = f"/api/v1/report-templates/business/{first}"
    assert design_id not in {row["id"] for row in owner.get(legacy).json()["items"]}
    assert owner.get(f"/api/v1/report-templates/{design_id}/business/{first}").status_code == 404
    assert (
        owner.post(
            f"/api/v1/report-templates/{design_id}/business/{first}/publish",
            json={"published": True},
        ).status_code
        == 404
    )
    legacy_id = (
        owner.post(
            legacy,
            json={
                **SCOPE,
                "name": "HTML fixture",
                "engine": "jinja2",
                "content_html": "<p>Hello</p>",
            },
        )
        .raise_for_status()
        .json()["id"]
    )
    legacy_path = f"/api/v1/report-templates/{legacy_id}/business/{first}"
    owner.put(legacy_path, json={"content_html": "<p>Updated</p>"}).raise_for_status()
    assert owner.get(legacy_path).json()["content_html"] == "<p>Updated</p>"


def test_paper_settings_round_trip_independently_for_same_scope(studio):
    _, first, _, _ = studio
    owner = _client(studio, "owner")
    sheet = {
        "preset": "A5",
        "orientation": "landscape",
        "margins_mm": {"top": 12, "right": 15, "bottom": 10, "left": 8},
    }
    roll = {
        "preset": "customRoll",
        "orientation": "portrait",
        "width_mm": 80.5,
        "margins_mm": {"top": 3, "right": 4, "bottom": 4, "left": 0},
    }
    drafts = [
        _create(owner, first, design={**DESIGN, "paper": paper})
        .raise_for_status().json()
        for paper in (sheet, roll)
    ]
    assert drafts[0]["id"] != drafts[1]["id"]
    for saved, expected in zip(drafts, (sheet, roll), strict=True):
        response = _client(studio, "owner").get(f"{_path(first)}/{saved['id']}", params=SCOPE)
        assert response.raise_for_status().json()["design"]["paper"] == expected

    path = f"{_path(first)}/{drafts[1]['id']}"
    invalid = {**roll, "margins_mm": {**roll["margins_mm"], "left": 76.5}}
    body = {"name": "فیش", "expected_version": 1, "design": {**DESIGN, "paper": invalid}}
    assert owner.put(path, params=SCOPE, json=body).status_code == 400
    assert owner.get(path, params=SCOPE).raise_for_status().json() == drafts[1]


def test_html_and_visual_are_versioned_together(studio):
    _, first, second, _ = studio
    owner = _client(studio, "owner")
    outsider = _client(studio, "outsider", second)
    html = (
        '<!doctype html><html lang="fa" dir="rtl"><style>td{color:#145}</style>'
        "<table><tr><td>شرح ۲</td><td>{{ invoice.code }}</td></tr></table></html>\n"
    )
    design = {**DESIGN, "schema_version": 2, "mode": "html", "html_source": html}
    response = owner.post(
        _path(first), params=SCOPE,
        json={"name": "طرح HTML شمارهٔ ۲", "design": design, "request_id": str(uuid4())},
    ).raise_for_status()
    created = response.json()
    draft_id = created["id"]
    path = f"{_path(first)}/{draft_id}"
    assert _client(studio, "owner").get(path, params=SCOPE).json() == created
    assert created["design"] == design
    with SessionLocal() as db:
        assert db.get(ReportTemplate, draft_id).assets["document_studio_design"] == design
    update = {"name": created["name"], "design": {**design, "mode": "visual"}, "expected_version": 1}
    assert owner.put(path, params={**SCOPE, "subtype": "receipt"}, json=update).status_code == 404
    assert outsider.put(f"{_path(second)}/{draft_id}", params=SCOPE, json=update).status_code == 404
    saved = owner.put(path, params=SCOPE, json=update).raise_for_status().json()
    assert saved["id"] == draft_id and saved["version"] == 2
    assert saved["design"] == update["design"]
    assert owner.put(path, params=SCOPE, json=update).status_code == 409
    invalid = {**update, "expected_version": 2, "design": {**design, "html_source": "\x00"}}
    assert owner.put(path, params=SCOPE, json=invalid).status_code == 400
    assert _client(studio, "owner").get(path, params=SCOPE).json() == saved


def test_concurrent_create_and_update(studio):
    _, first, _, _ = studio
    key = str(uuid4())

    def race(action):
        barrier = Barrier(2)

        def attempt(i):
            with _client(studio, "owner") as client:
                barrier.wait(timeout=10)
                return action(client, i)

        with ThreadPoolExecutor(max_workers=2) as pool:
            return list(pool.map(attempt, range(2)))

    creates = race(lambda client, _: _create(client, first, request_id=key))
    for response in creates:
        response.raise_for_status()
    assert creates[0].json() == creates[1].json()
    draft_id = creates[0].json()["id"]
    path = f"{_path(first)}/{draft_id}"
    writes = race(
        lambda client, index: client.put(
            path,
            params=SCOPE,
            json={"name": f"winner {index}", "design": DESIGN, "expected_version": 1},
        )
    )
    assert sorted(result.status_code for result in writes) == [200, 409]
    with SessionLocal() as db:
        assert db.get(ReportTemplate, draft_id).version == 2
        assert (
            db.query(ReportTemplate)
            .filter(ReportTemplate.assets["document_studio_request"].as_string() == key)
            .count()
            == 1
        )


@pytest.mark.parametrize("unknown_version", [False, True])
def test_bad_design_cannot_replace_storage(studio, unknown_version):
    _, first, _, _ = studio
    client = _client(studio, "owner")
    saved = _create(client, first).raise_for_status().json()
    bad = deepcopy(DESIGN)
    if unknown_version:
        bad["schema_version"] = 99
    else:
        bad["nodes"][1]["children"].append(1)
    path = f"{_path(first)}/{saved['id']}"
    update = {"name": "overwrite", "design": bad, "expected_version": 1}
    assert client.put(path, params=SCOPE, json=update).status_code == 400
    assert client.get(path, params=SCOPE).json() == saved
    with SessionLocal.begin() as db:
        row = db.get(ReportTemplate, saved["id"])
        row.assets = {**row.assets, "document_studio_design": bad}
    assert client.get(path, params=SCOPE).status_code == 422
    assert client.put(path, params=SCOPE, json={**update, "design": DESIGN}).status_code == 422
    with SessionLocal() as db:
        row = db.get(ReportTemplate, saved["id"])
        assert row.version == 1 and row.assets["document_studio_design"] == bad
