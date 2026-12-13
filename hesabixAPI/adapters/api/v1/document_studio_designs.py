import re
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.orm import Session

from adapters.db.session import get_db
from app.core.auth_dependency import AuthContext, get_current_user
from app.core.permissions import require_business_access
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
