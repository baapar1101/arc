"""Versioned editable drafts stored in the existing report-template table."""

import json
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from adapters.db.models.business import Business
from adapters.db.models.report_template import DOCUMENT_STUDIO_ENGINE, ReportTemplate
from app.core.responses import ApiError
from app.services.pdf.page_size import RECEIPT_PAGE_HEIGHT, canonical_receipt_width
from app.services.report_template_scope_registry import ScopeMeta

_Container = Literal["row", "column", "rowReverse", "columnReverse", "grid"]
_Kind = Literal["row", "column", "rowReverse", "columnReverse", "grid", "text", "image", "table"]
_NodeId = Annotated[int, Field(ge=0, le=2_147_483_646)]
_Paint = dict[str, str | bool | int | float]
_SpacingKey = Literal[
    "marginTop", "marginRight", "marginBottom", "marginLeft",
    "paddingTop", "paddingRight", "paddingBottom", "paddingLeft",
    "rowGap", "columnGap",
]


class _WireModel(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", allow_inf_nan=False)


class _Mark(_WireModel):
    start: int = Field(ge=0)
    end: int
    paint: _Paint


class _Override(_WireModel):
    layout: _Container | None = None
    width: int | None = Field(default=None, ge=10, le=100)
    gap: int | None = Field(default=None, ge=0, le=40)
    font_size: int | None = Field(default=None, alias="fontSize", ge=10, le=42)


class _Format(_WireModel):
    decimals: int | None = Field(default=None, ge=0, le=8)
    grouped: bool = True
    persian_digits: bool = Field(default=False, alias="persianDigits")
    currency: bool = False
    calendar: Literal["source", "jalali", "gregorian"] = "source"
    date_pattern: Literal["slash", "iso"] = Field(default="slash", alias="datePattern")
    prefix: str = ""
    suffix: str = ""
    empty: str = "—"
    hide_empty: bool = Field(default=False, alias="hideEmpty")
    yes: str | None = None
    no: str | None = None


class _Table(_WireModel):
    styles: dict[str, _Paint] = Field(default_factory=dict)
    cell_patterns: dict[str, str] = Field(default_factory=dict, alias="cellPatterns")
    footer_field: str = Field(default="", alias="footerField")
    footer_label: str = Field(default="", alias="footerLabel")


class _Node(_WireModel):
    id: _NodeId
    kind: _Kind
    children: list[_NodeId] = Field(default_factory=list)
    text: str = ""
    image: str = ""
    collection: str = ""
    columns: list[str] = Field(default_factory=list)
    width: int = Field(default=100, ge=10, le=100)
    gap: int = Field(default=10, ge=0, le=40)
    font_size: int = Field(default=16, alias="fontSize", ge=10, le=42)
    font: Literal["document", "vazirmatn", "yekan"] = "document"
    alignment: Literal["start", "center", "end"] = "start"
    paint: _Paint = Field(default_factory=dict)
    table: _Table = Field(default_factory=_Table)
    marks: list[_Mark] = Field(default_factory=list)
    formats: dict[str, _Format] = Field(default_factory=dict)
    overrides: dict[Literal["tablet", "mobile"], _Override] = Field(default_factory=dict)
    orders: dict[Literal["tablet", "mobile"], Annotated[int, Field(ge=-1000, le=1000)]] = Field(
        default_factory=dict
    )
    spacing: dict[
        Literal["tablet", "mobile"],
        dict[_SpacingKey, Annotated[float, Field(ge=0, le=2000)]],
    ] = Field(default_factory=dict)


_SHEETS = {
    "A3": (297, 420), "A4": (210, 297), "A5": (148, 210), "A6": (105, 148),
    "Letter": (215.9, 279.4), "Legal": (215.9, 355.6),
}
_Margin = Annotated[float, Field(ge=0, le=100)]


class _Margins(_WireModel):
    top: _Margin
    right: _Margin
    bottom: _Margin
    left: _Margin


class _Paper(_WireModel):
    preset: Literal[
        "A3", "A4", "A5", "A6", "Letter", "Legal", "58mm", "60mm", "80mm",
        "100mm", "customSheet", "customRoll",
    ]
    orientation: Literal["portrait", "landscape"]
    width_mm: float | None = Field(default=None, ge=20, le=2000)
    height_mm: float | None = Field(default=None, ge=20, le=2000)
    margins_mm: _Margins

    @model_validator(mode="after")
    def printable(self) -> "_Paper":
        if self.preset == "customSheet":
            if self.width_mm is None or self.height_mm is None:
                raise ValueError("Missing sheet dimensions")
            width, height = self.width_mm, self.height_mm
        elif self.preset == "customRoll":
            if self.width_mm is None or self.height_mm is not None or self.width_mm > 500:
                raise ValueError("Invalid roll dimensions")
            width, height = self.width_mm, float(RECEIPT_PAGE_HEIGHT.removesuffix("mm"))
        else:
            if self.width_mm is not None or self.height_mm is not None:
                raise ValueError("Preset dimensions cannot be overridden")
            if self.preset in _SHEETS:
                width, height = _SHEETS[self.preset]
            else:
                token = canonical_receipt_width(self.preset)
                if token is None:
                    raise ValueError("Invalid roll preset")
                width = float(token.removesuffix("mm"))
                height = float(RECEIPT_PAGE_HEIGHT.removesuffix("mm"))
        if self.orientation == "landscape":
            if self.preset == "customRoll" or self.preset.endswith("mm"):
                raise ValueError("Roll orientation must be portrait")
            width, height = height, width
        margins = self.margins_mm
        if margins.left + margins.right >= width or margins.top + margins.bottom >= height:
            raise ValueError("No printable area")
        return self


class _Snapshot(_WireModel):
    nodes: list[_Node] = Field(min_length=1, max_length=1000)
    paper: _Paper | None = None

    @model_validator(mode="after")
    def paper_is_object_when_present(self) -> "_Snapshot":
        if "paper" in self.model_fields_set and self.paper is None:
            raise ValueError("Paper must be an object")
        return self


class _VisualSnapshot(_Snapshot):
    schema_version: Literal[1]


class _HtmlSnapshot(_Snapshot):
    schema_version: Literal[2]
    mode: Literal["visual", "html"]
    html_source: str = Field(max_length=1_000_000, pattern=r"^[^\x00]*$")


def _design_error(code: str, *, reading: bool) -> ApiError:
    return ApiError(code, code, http_status=422 if reading else 400)


def validate_design(value: object, *, reading: bool = False) -> dict:
    if not isinstance(value, dict) or type(value.get("schema_version")) is not int:
        raise _design_error("DOCUMENT_STUDIO_INVALID_DESIGN", reading=reading)
    version = value["schema_version"]
    if version not in (1, 2):
        raise _design_error("DOCUMENT_STUDIO_UNSUPPORTED_VERSION", reading=reading)
    try:
        snapshot = (_VisualSnapshot if version == 1 else _HtmlSnapshot).model_validate(value)
        if len(json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf-8")) > 2_000_000:
            raise ValueError
        by_id = {node.id: node for node in snapshot.nodes}
        if len(by_id) != len(snapshot.nodes) or by_id[0].kind != "column":
            raise ValueError
        seen = set()
        stack = [(0, 0)]
        while stack:
            node_id, depth = stack.pop()
            if node_id in seen or depth > 64:
                raise ValueError
            seen.add(node_id)
            node = by_id[node_id]
            if node.kind not in ("row", "column", "rowReverse", "columnReverse", "grid") and (
                node.children or any(item.layout is not None for item in node.overrides.values())
            ):
                raise ValueError
            length = len(node.text.encode("utf-16-le")) // 2
            if any(not mark.start < mark.end <= length for mark in node.marks):
                raise ValueError
            stack.extend((child, depth + 1) for child in node.children)
        if seen != by_id.keys():
            raise ValueError
    except (ValidationError, ValueError, KeyError, UnicodeError) as exc:
        raise _design_error("DOCUMENT_STUDIO_INVALID_DESIGN", reading=reading) from exc
    return value


def _drafts(db: Session, business_id: int, scope: ScopeMeta):
    return db.query(ReportTemplate).filter(
        ReportTemplate.business_id == business_id,
        ReportTemplate.module_key == scope.module_key,
        ReportTemplate.subtype == scope.subtype,
        ReportTemplate.engine == DOCUMENT_STUDIO_ENGINE,
        ReportTemplate.status == "draft",
    )


def list_drafts(db: Session, business_id: int, scope: ScopeMeta) -> list[dict]:
    rows = (
        _drafts(db, business_id, scope)
        .with_entities(ReportTemplate.id, ReportTemplate.name, ReportTemplate.version)
        .order_by(ReportTemplate.updated_at.desc(), ReportTemplate.id.desc())
        .all()
    )
    return [{"id": row.id, "name": row.name, "version": row.version} for row in rows]


def _get_draft(db: Session, business_id: int, scope: ScopeMeta, draft_id: int):
    return _drafts(db, business_id, scope).filter(ReportTemplate.id == draft_id)


def read_draft(db: Session, business_id: int, scope: ScopeMeta, draft_id: int):
    row = _get_draft(db, business_id, scope, draft_id).first()
    if row is None:
        raise ApiError("NOT_FOUND", "NOT_FOUND", http_status=404)
    return row


def stored_design(row: ReportTemplate) -> dict:
    raw = row.assets.get("document_studio_design") if isinstance(row.assets, dict) else None
    return validate_design(raw, reading=True)


def draft_summary(row: ReportTemplate) -> dict:
    return {"id": row.id, "name": row.name, "version": row.version}


def draft_detail(row: ReportTemplate) -> dict:
    return {**draft_summary(row), "design": stored_design(row)}


def create_draft(
    db: Session,
    business_id: int,
    scope: ScopeMeta,
    user_id: int,
    name: str,
    design: dict,
    request_id: str,
) -> dict:
    validate_design(design)
    # The existing business row serializes check-and-insert for repeated client requests.
    db.execute(select(Business.id).where(Business.id == business_id).with_for_update()).scalar_one()
    existing = (
        _drafts(db, business_id, scope)
        .filter(ReportTemplate.assets["document_studio_request"].as_string() == request_id)
        .first()
    )
    if existing is not None:
        if existing.version != 1:
            raise ApiError(
                "DOCUMENT_STUDIO_VERSION_CONFLICT", "DOCUMENT_STUDIO_VERSION_CONFLICT", 409
            )
        return draft_detail(existing)
    row = ReportTemplate(
        business_id=business_id,
        module_key=scope.module_key,
        subtype=scope.subtype,
        name=name,
        engine=DOCUMENT_STUDIO_ENGINE,
        status="draft",
        is_default=False,
        version=1,
        content_html="",
        created_by=user_id,
        assets={"document_studio_design": design, "document_studio_request": request_id},
    )
    db.add(row)
    db.flush()
    result = {**draft_summary(row), "design": design}
    db.commit()
    return result


def update_draft(
    db: Session,
    business_id: int,
    scope: ScopeMeta,
    draft_id: int,
    expected_version: int,
    name: str,
    design: dict,
) -> dict:
    row = _get_draft(db, business_id, scope, draft_id).with_for_update().first()
    if row is None:
        raise ApiError("NOT_FOUND", "NOT_FOUND", http_status=404)
    if row.version != expected_version:
        raise ApiError("DOCUMENT_STUDIO_VERSION_CONFLICT", "DOCUMENT_STUDIO_VERSION_CONFLICT", 409)
    stored_design(row)
    validate_design(design)
    row.name = name
    row.assets = {**row.assets, "document_studio_design": design}
    row.version += 1
    result = {**draft_summary(row), "design": design}
    db.commit()
    return result
