import re
from base64 import b64encode
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from adapters.db.models.document import Document
from adapters.db.models.fiscal_year import FiscalYear
from adapters.db.session import get_db
from app.core.auth_dependency import AuthContext, get_current_user
from app.core.permissions import require_business_access, require_business_permission_by_entity_dep
from app.core.responses import ApiError
from app.services import document_studio_design as drafts
from app.services.report_template_scope_registry import ScopeMeta, get_scope_meta

router = APIRouter(prefix="/business/{business_id}/document-studio/designs")


def preserves_document_studio_text(path: str, api_prefix: str) -> bool:
    return (
        re.fullmatch(
            rf"{re.escape(api_prefix.rstrip('/'))}/report-templates/business/[0-9]+"
            r"/document-studio/designs(?:/[0-9]+)?",
            path,
        )
        is not None
    )


def _scope(
    module_key: Annotated[str, Query(max_length=64)],
    subtype: Annotated[str | None, Query(max_length=64)] = None,
) -> ScopeMeta:
    scope = get_scope_meta(module_key, subtype)
    if scope is None:
        raise ApiError("VALIDATION_ERROR", "VALIDATION_ERROR", 400)
    return scope


def _designer(
    business_id: int, ctx: Annotated[AuthContext, Depends(get_current_user)]
) -> AuthContext:
    # All studio designs are drafts, which the existing contract reserves for writers.
    if ctx.business_id != business_id or not ctx.can_write_section("report_templates"):
        raise ApiError("FORBIDDEN", "FORBIDDEN", 403)
    return ctx


class _DraftWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(max_length=160)
    design: dict

    @field_validator("name")
    @classmethod
    def _trim_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("FIELD_REQUIRED")
        return value


class _DraftCreate(_DraftWrite):
    request_id: UUID


class _DraftUpdate(_DraftWrite):
    expected_version: int = Field(strict=True, ge=1)


@router.get("")
@require_business_access("business_id")
def list_designs(
    request: Request,
    business_id: int,
    scope: Annotated[ScopeMeta, Depends(_scope)],
    ctx: Annotated[AuthContext, Depends(_designer)],
    db: Annotated[Session, Depends(get_db)],
):
    return {"items": drafts.list_drafts(db, business_id, scope)}


@router.get("/{draft_id}")
@require_business_access("business_id")
def get_design(
    request: Request,
    business_id: int,
    draft_id: int,
    scope: Annotated[ScopeMeta, Depends(_scope)],
    ctx: Annotated[AuthContext, Depends(_designer)],
    db: Annotated[Session, Depends(get_db)],
):
    return drafts.draft_detail(drafts.read_draft(db, business_id, scope, draft_id))


@router.post("")
@require_business_access("business_id")
def create_design(
    request: Request,
    business_id: int,
    body: _DraftCreate,
    scope: Annotated[ScopeMeta, Depends(_scope)],
    ctx: Annotated[AuthContext, Depends(_designer)],
    db: Annotated[Session, Depends(get_db)],
):
    return drafts.create_draft(
        db, business_id, scope, ctx.get_user_id(), body.name, body.design, str(body.request_id)
    )


@router.put("/{draft_id}")
@require_business_access("business_id")
def update_design(
    request: Request,
    business_id: int,
    draft_id: int,
    body: _DraftUpdate,
    scope: Annotated[ScopeMeta, Depends(_scope)],
    ctx: Annotated[AuthContext, Depends(_designer)],
    db: Annotated[Session, Depends(get_db)],
):
    return drafts.update_draft(
        db, business_id, scope, draft_id, body.expected_version, body.name, body.design
    )


@router.get("/{draft_id}/invoices/{invoice_id}/render")
@require_business_access("business_id")
async def render_saved_invoice(
    request: Request,
    business_id: int,
    draft_id: int,
    invoice_id: int,
    scope: Annotated[ScopeMeta, Depends(_scope)],
    ctx: Annotated[AuthContext, Depends(_designer)],
    db: Annotated[Session, Depends(get_db)],
    expected_version: Annotated[int, Query(ge=1)],
    fiscal_year_id: Annotated[int | None, Header(alias="X-Fiscal-Year-ID", gt=0)] = None,
    _: None = Depends(require_business_permission_by_entity_dep("invoices", "view", Document, "invoice_id")),
):
    from adapters.api.v1.invoices import SUPPORTED_INVOICE_TYPES, prepare_invoice_print
    from app.services.document_studio_invoice_render import invoice_html, paper_geometry, render_pdf

    def unavailable(code: str, status: int) -> ApiError:
        return ApiError(code, code, http_status=status)

    if scope.module_key != "invoices" or scope.subtype not in ("detail", "receipt"):
        raise unavailable("NOT_FOUND", 404)
    if fiscal_year_id is None:
        raise unavailable("DOCUMENT_STUDIO_FISCAL_YEAR_REQUIRED", 400)
    invoice = (
        db.query(Document).join(FiscalYear, Document.fiscal_year_id == FiscalYear.id)
        .filter(
            Document.id == invoice_id,
            Document.business_id == business_id,
            Document.fiscal_year_id == fiscal_year_id,
            FiscalYear.business_id == business_id,
            Document.document_type.in_(SUPPORTED_INVOICE_TYPES),
        )
        .first()
    )
    if invoice is None:
        raise unavailable("NOT_FOUND", 404)
    draft = drafts.read_draft(db, business_id, scope, draft_id)
    render_version = draft.version
    if render_version != expected_version:
        raise unavailable("DOCUMENT_STUDIO_VERSION_CONFLICT", 409)
    design = drafts.stored_design(draft)
    if design.get("mode") == "html":
        raise unavailable("DOCUMENT_STUDIO_BLOCKS_REQUIRED", 422)

    context, _, _ = await prepare_invoice_print(
        db, request, ctx, business_id, invoice_id, preview=True
    )
    html = invoice_html(design, context, scope.subtype)
    pdf = await run_in_threadpool(render_pdf, html)
    width, height, _ = paper_geometry(design.get("paper"))
    return JSONResponse(
        {
            "html": html,
            "pdf_base64": b64encode(pdf).decode("ascii"),
            "invoice_code": str(context["invoice"]["code"]),
            "design_version": render_version,
            "width_mm": width,
            "height_mm": height,
        },
        headers={"Cache-Control": "no-store"},
    )
