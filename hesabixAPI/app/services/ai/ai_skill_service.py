"""
مدیریت مهارت‌های AI: import، نصب، انتشار، فعال/غیرفعال.
"""
from __future__ import annotations

import logging
from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional, Set, Tuple

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from adapters.db.models.ai_skill import (
    AISkillInstall,
    AISkillPackage,
    AISkillSourceType,
    AISkillVisibility,
)
from adapters.db.models.business import Business
from adapters.db.models.user import User
from app.services.ai.ai_skill_parser import (
    CompatibilityReport,
    build_compatibility_report,
    compose_skill_md,
    extract_skill_from_zip,
    merge_compat_into_report,
    parse_compat_yaml,
    parse_skill_md,
    validate_description,
    validate_skill_slug,
)

_logger = logging.getLogger(__name__)

# مهارت‌های prebuilt Anthropic — فاز ۲ runtime native
ANTHROPIC_PREBUILT_CATALOG: List[Dict[str, str]] = [
    {
        "anthropic_skill_id": "pdf",
        "skill_slug": "pdf",
        "title": "PDF Processing",
        "description": "Extract text and tables from PDF files, fill forms, merge documents. Use when working with PDFs.",
        "source_type": AISkillSourceType.ANTHROPIC_PREBUILT.value,
    },
    {
        "anthropic_skill_id": "xlsx",
        "skill_slug": "xlsx",
        "title": "Excel (xlsx)",
        "description": "Create and analyze Excel spreadsheets. Use when building spreadsheets or analyzing tabular data.",
        "source_type": AISkillSourceType.ANTHROPIC_PREBUILT.value,
    },
    {
        "anthropic_skill_id": "docx",
        "skill_slug": "docx",
        "title": "Word (docx)",
        "description": "Create and edit Word documents. Use for document generation and formatting.",
        "source_type": AISkillSourceType.ANTHROPIC_PREBUILT.value,
    },
    {
        "anthropic_skill_id": "pptx",
        "skill_slug": "pptx",
        "title": "PowerPoint (pptx)",
        "description": "Create and edit presentations. Use when building slide decks.",
        "source_type": AISkillSourceType.ANTHROPIC_PREBUILT.value,
    },
]


def _compatibility_for_parsed(parsed: Any) -> CompatibilityReport:
    report = build_compatibility_report(parsed)
    compat_raw = (parsed.bundle_files or {}).get("hesabix.compat.yaml", {}).get("content")
    if compat_raw:
        report = merge_compat_into_report(parsed, parse_compat_yaml(str(compat_raw)))
    return report


def _normalize_tags(raw: Any) -> List[str]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        return []
    out: List[str] = []
    for t in raw[:30]:
        if isinstance(t, str):
            s = t.strip()
            if s and len(s) <= 64:
                out.append(s)
    return out[:20]


def _parsed_to_package_fields(
    parsed: Any,
    *,
    title: Optional[str],
    source_type: str,
    compatibility: CompatibilityReport,
) -> Dict[str, Any]:
    return {
        "skill_slug": parsed.skill_slug,
        "title": (title or parsed.skill_slug).strip()[:255],
        "description": parsed.description,
        "skill_body": parsed.skill_body,
        "source_type": source_type,
        "bundle_files": parsed.bundle_files or None,
        "allowed_tool_names": parsed.allowed_tool_names or None,
        "compatibility_report": compatibility.to_dict(),
        "has_scripts": parsed.has_scripts,
    }


def import_skill_zip(
    db: Session,
    *,
    business_id: int,
    user_id: int,
    data: bytes,
    title: Optional[str] = None,
    source_repo_url: Optional[str] = None,
) -> AISkillPackage:
    parsed = extract_skill_from_zip(data)
    compatibility = _compatibility_for_parsed(parsed)
    fields = _parsed_to_package_fields(
        parsed,
        title=title,
        source_type=AISkillSourceType.PORTABLE.value,
        compatibility=compatibility,
    )
    pkg = AISkillPackage(
        **fields,
        owner_business_id=business_id,
        publisher_user_id=user_id,
        publisher_business_id=business_id,
        visibility=AISkillVisibility.DRAFT.value,
        version_label="1.0.0",
        source_repo_url=source_repo_url,
    )
    db.add(pkg)
    db.commit()
    db.refresh(pkg)
    return pkg


def create_native_skill(
    db: Session,
    *,
    business_id: int,
    user_id: int,
    skill_slug: str,
    title: str,
    description: str,
    skill_body: str,
    allowed_tool_names: Optional[List[str]] = None,
    tags: Any = None,
) -> AISkillPackage:
    err = validate_skill_slug(skill_slug)
    if err:
        raise ValueError(err)
    err = validate_description(description)
    if err:
        raise ValueError(err)
    body = (skill_body or "").strip()
    if not body:
        raise ValueError("SKILL_BODY_REQUIRED")

    md = compose_skill_md(
        skill_slug=skill_slug.strip().lower(),
        description=description.strip(),
        skill_body=body,
        allowed_tool_names=allowed_tool_names,
    )
    parsed = parse_skill_md(md)
    parsed.allowed_tool_names = list(allowed_tool_names or [])
    compatibility = _compatibility_for_parsed(parsed)

    pkg = AISkillPackage(
        **_parsed_to_package_fields(
            parsed,
            title=title,
            source_type=AISkillSourceType.HESABIX_NATIVE.value,
            compatibility=compatibility,
        ),
        owner_business_id=business_id,
        publisher_user_id=user_id,
        publisher_business_id=business_id,
        visibility=AISkillVisibility.DRAFT.value,
        version_label="1.0.0",
        tags=_normalize_tags(tags),
        short_description=description[:512],
    )
    db.add(pkg)
    db.commit()
    db.refresh(pkg)
    return pkg


def _owned_skill_by_slug(
    db: Session,
    business_id: int,
    skill_slug: str,
) -> Optional[AISkillPackage]:
    slug = (skill_slug or "").strip().lower()
    if not slug:
        return None
    return (
        db.query(AISkillPackage)
        .filter(
            AISkillPackage.owner_business_id == business_id,
            AISkillPackage.skill_slug == slug,
        )
        .order_by(AISkillPackage.id.desc())
        .first()
    )


def _installed_skill_by_slug(
    db: Session,
    business_id: int,
    skill_slug: str,
) -> Optional[AISkillInstall]:
    slug = (skill_slug or "").strip().lower()
    if not slug:
        return None
    return (
        db.query(AISkillInstall)
        .options(joinedload(AISkillInstall.package))
        .join(AISkillPackage, AISkillPackage.id == AISkillInstall.package_id)
        .filter(
            AISkillInstall.business_id == business_id,
            AISkillPackage.skill_slug == slug,
        )
        .order_by(AISkillInstall.id.desc())
        .first()
    )


def update_native_skill(
    db: Session,
    *,
    business_id: int,
    package_id: Optional[int] = None,
    skill_slug: Optional[str] = None,
    title: Optional[str] = None,
    description: Optional[str] = None,
    skill_body: Optional[str] = None,
    allowed_tool_names: Optional[List[str]] = None,
    tags: Any = None,
) -> AISkillPackage:
    pkg: Optional[AISkillPackage] = None
    if package_id:
        pkg = db.get(AISkillPackage, int(package_id))
    elif skill_slug:
        pkg = _owned_skill_by_slug(db, business_id, skill_slug)
    if not pkg or pkg.owner_business_id != business_id:
        raise ValueError("SKILL_PACKAGE_NOT_FOUND")
    if pkg.is_official:
        raise ValueError("SKILL_OFFICIAL_READONLY")
    if pkg.source_type != AISkillSourceType.HESABIX_NATIVE.value:
        raise ValueError("SKILL_NOT_NATIVE")

    next_title = (title if title is not None else pkg.title) or pkg.skill_slug
    next_description = description if description is not None else pkg.description
    next_body = skill_body if skill_body is not None else pkg.skill_body
    err = validate_description(str(next_description or ""))
    if err:
        raise ValueError(err)
    body = str(next_body or "").strip()
    if not body:
        raise ValueError("SKILL_BODY_REQUIRED")

    tools = (
        list(allowed_tool_names)
        if allowed_tool_names is not None
        else list(pkg.allowed_tool_names or [])
    )
    md = compose_skill_md(
        skill_slug=pkg.skill_slug,
        description=str(next_description).strip(),
        skill_body=body,
        allowed_tool_names=tools,
    )
    parsed = parse_skill_md(md)
    parsed.allowed_tool_names = tools
    compatibility = _compatibility_for_parsed(parsed)
    fields = _parsed_to_package_fields(
        parsed,
        title=str(next_title).strip()[:255],
        source_type=pkg.source_type,
        compatibility=compatibility,
    )
    pkg.title = fields["title"]
    pkg.description = fields["description"]
    pkg.skill_body = fields["skill_body"]
    pkg.allowed_tool_names = fields["allowed_tool_names"]
    pkg.compatibility_report = fields["compatibility_report"]
    pkg.has_scripts = fields["has_scripts"]
    pkg.short_description = str(next_description).strip()[:512]
    if tags is not None:
        pkg.tags = _normalize_tags(tags)
    pkg.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(pkg)
    return pkg


def create_and_install_native_skill(
    db: Session,
    *,
    business_id: int,
    user_id: int,
    skill_slug: str,
    title: str,
    description: str,
    skill_body: str,
    allowed_tool_names: Optional[List[str]] = None,
    tags: Any = None,
) -> Tuple[AISkillPackage, AISkillInstall, bool]:
    """ساخت یا به‌روزرسانی مهارت بومی و نصب فعال روی همین کسب‌وکار."""
    slug = (skill_slug or "").strip().lower()
    owned = _owned_skill_by_slug(db, business_id, slug)
    installed = _installed_skill_by_slug(db, business_id, slug)
    if installed and installed.package and installed.package.owner_business_id != business_id:
        raise ValueError("SKILL_SLUG_ALREADY_INSTALLED")
    updated = False
    if owned:
        pkg = update_native_skill(
            db,
            business_id=business_id,
            package_id=owned.id,
            title=title,
            description=description,
            skill_body=skill_body,
            allowed_tool_names=allowed_tool_names,
            tags=tags,
        )
        updated = True
    else:
        pkg = create_native_skill(
            db,
            business_id=business_id,
            user_id=user_id,
            skill_slug=slug,
            title=title,
            description=description,
            skill_body=skill_body,
            allowed_tool_names=allowed_tool_names,
            tags=tags,
        )
    inst = install_package(
        db,
        business_id=business_id,
        user_id=user_id,
        package_id=pkg.id,
    )
    if not inst.is_enabled:
        inst.is_enabled = True
        db.commit()
        db.refresh(inst)
    return pkg, inst, updated


def import_skill_from_git(
    db: Session,
    *,
    business_id: int,
    user_id: int,
    git_url: str,
    title: Optional[str] = None,
) -> AISkillPackage:
    from app.services.ai.ai_skill_git_import import import_skill_from_git_url

    skill_zip, ref = import_skill_from_git_url(git_url)
    return import_skill_zip(
        db,
        business_id=business_id,
        user_id=user_id,
        data=skill_zip,
        title=title,
        source_repo_url=ref.source_url,
    )


def _business_has_purchased(db: Session, business_id: int, package_id: int) -> bool:
    from adapters.db.models.ai_skill import AISkillPurchase

    return (
        db.query(AISkillPurchase)
        .filter(
            AISkillPurchase.business_id == business_id,
            AISkillPurchase.package_id == package_id,
        )
        .first()
        is not None
    )


def purchase_skill_package(
    db: Session,
    *,
    business_id: int,
    user_id: int,
    package_id: int,
) -> Dict[str, Any]:
    from adapters.db.models.ai_skill import AISkillPurchase
    from app.services.system_settings_service import get_marketplace_publisher_share_percent
    from app.services.wallet_service import charge_wallet_for_service, credit_wallet_for_service

    pkg = db.get(AISkillPackage, package_id)
    if not pkg:
        raise ValueError("SKILL_PACKAGE_NOT_FOUND")
    price = Decimal(str(pkg.price_amount or 0))
    if price <= 0:
        return {"purchased": True, "free": True}
    if _business_has_purchased(db, business_id, package_id):
        return {"purchased": True, "already_owned": True}

    charge = charge_wallet_for_service(
        db,
        business_id,
        price,
        description=f"خرید مهارت AI: {pkg.title}",
        tx_type="ai_skill_purchase",
        extra_info={"skill_package_id": package_id, "skill_slug": pkg.skill_slug},
    )
    row = AISkillPurchase(
        package_id=package_id,
        business_id=business_id,
        user_id=user_id,
        amount=float(price),
        currency_id=pkg.currency_id,
        wallet_transaction_id=charge.get("transaction_id"),
    )
    db.add(row)
    db.flush()

    publisher_biz = pkg.publisher_business_id
    if publisher_biz and int(publisher_biz) != int(business_id) and not pkg.is_official:
        share_pct = Decimal(str(get_marketplace_publisher_share_percent(db)))
        publisher_amount = (price * share_pct / Decimal("100")).quantize(Decimal("0.01"))
        platform_fee = (price - publisher_amount).quantize(Decimal("0.01"))
        row.publisher_amount = float(publisher_amount)
        row.platform_fee = float(platform_fee)
        if publisher_amount > 0:
            pub_credit = credit_wallet_for_service(
                db,
                int(publisher_biz),
                publisher_amount,
                description=f"فروش مهارت AI: {pkg.title}",
                tx_type="ai_skill_sale_credit",
                extra_info={
                    "skill_package_id": package_id,
                    "skill_slug": pkg.skill_slug,
                    "purchase_id": row.id,
                    "buyer_business_id": business_id,
                },
            )
            row.publisher_wallet_transaction_id = pub_credit.get("transaction_id")

    db.commit()
    return {
        "purchased": True,
        "wallet": charge,
        "publisher_amount": row.publisher_amount,
        "platform_fee": row.platform_fee,
    }


def get_package_for_business(db: Session, package_id: int, business_id: int) -> Optional[AISkillPackage]:
    return (
        db.query(AISkillPackage)
        .filter(
            AISkillPackage.id == package_id,
            or_(
                AISkillPackage.owner_business_id == business_id,
                AISkillPackage.visibility == AISkillVisibility.PUBLISHED.value,
            ),
        )
        .first()
    )


def install_package(
    db: Session,
    *,
    business_id: int,
    user_id: int,
    package_id: int,
) -> AISkillInstall:
    pkg = db.get(AISkillPackage, package_id)
    if not pkg:
        raise ValueError("SKILL_PACKAGE_NOT_FOUND")
    owned = pkg.owner_business_id == business_id
    if pkg.visibility in (
        AISkillVisibility.DRAFT.value,
        AISkillVisibility.BUSINESS_ONLY.value,
    ) and not owned:
        raise ValueError("SKILL_PACKAGE_NOT_AVAILABLE")
    if pkg.visibility not in (
        AISkillVisibility.PUBLISHED.value,
        AISkillVisibility.BUSINESS_ONLY.value,
        AISkillVisibility.DRAFT.value,
    ) and not owned:
        raise ValueError("SKILL_PACKAGE_NOT_AVAILABLE")

    price = Decimal(str(pkg.price_amount or 0))
    if price > 0 and pkg.owner_business_id != business_id:
        if not _business_has_purchased(db, business_id, package_id):
            purchase_skill_package(
                db,
                business_id=business_id,
                user_id=user_id,
                package_id=package_id,
            )

    existing = (
        db.query(AISkillInstall)
        .filter(
            AISkillInstall.business_id == business_id,
            AISkillInstall.package_id == package_id,
        )
        .first()
    )
    if existing:
        return existing

    inst = AISkillInstall(
        package_id=package_id,
        business_id=business_id,
        installed_by_user_id=user_id,
        is_enabled=True,
    )
    pkg.install_count = int(pkg.install_count or 0) + 1
    db.add(inst)
    db.commit()
    db.refresh(inst)
    return inst


def set_installs_enabled(
    db: Session,
    *,
    business_id: int,
    enable_ids: Optional[List[int]] = None,
    disable_ids: Optional[List[int]] = None,
) -> List[AISkillInstall]:
    changed: List[AISkillInstall] = []
    for iid, enabled in [(enable_ids or [], True), (disable_ids or [], False)]:
        for install_id in iid:
            row = (
                db.query(AISkillInstall)
                .filter(
                    AISkillInstall.id == int(install_id),
                    AISkillInstall.business_id == business_id,
                )
                .first()
            )
            if row and row.is_enabled != enabled:
                row.is_enabled = enabled
                changed.append(row)
    if changed:
        db.commit()
        for row in changed:
            db.refresh(row)
    return changed


def list_installed(
    db: Session,
    business_id: int,
    *,
    enabled_only: bool = False,
) -> List[AISkillInstall]:
    q = (
        db.query(AISkillInstall)
        .options(joinedload(AISkillInstall.package))
        .filter(AISkillInstall.business_id == business_id)
    )
    if enabled_only:
        q = q.filter(AISkillInstall.is_enabled == True)  # noqa: E712
    return q.order_by(AISkillInstall.id.asc()).all()


def list_marketplace_packages(
    db: Session,
    *,
    skip: int = 0,
    take: int = 20,
    search: Optional[str] = None,
    tag: Optional[str] = None,
    source_type: Optional[str] = None,
    is_official: Optional[bool] = None,
) -> Tuple[List[AISkillPackage], int]:
    q = db.query(AISkillPackage).filter(
        AISkillPackage.visibility == AISkillVisibility.PUBLISHED.value
    )
    if source_type:
        q = q.filter(AISkillPackage.source_type == source_type)
    if is_official is True:
        q = q.filter(AISkillPackage.is_official == True)  # noqa: E712
    elif is_official is False:
        q = q.filter(AISkillPackage.is_official == False)  # noqa: E712
    if search:
        like = f"%{search.strip()}%"
        q = q.filter(
            or_(
                AISkillPackage.title.ilike(like),
                AISkillPackage.skill_slug.ilike(like),
                AISkillPackage.description.ilike(like),
            )
        )
  # tag filter — JSON contains simplified
    rows = q.order_by(AISkillPackage.published_at.desc().nullslast(), AISkillPackage.id.desc())
    total = rows.count()
    return rows.offset(skip).limit(take).all(), total


def ensure_anthropic_prebuilt_package(
    db: Session,
    anthropic_skill_id: str,
) -> AISkillPackage:
    sid = (anthropic_skill_id or "").strip().lower()
    entry = next(
        (e for e in ANTHROPIC_PREBUILT_CATALOG if e["anthropic_skill_id"] == sid),
        None,
    )
    if not entry:
        raise ValueError("ANTHROPIC_SKILL_UNKNOWN")
    existing = (
        db.query(AISkillPackage)
        .filter(
            AISkillPackage.source_type == AISkillSourceType.ANTHROPIC_PREBUILT.value,
            AISkillPackage.anthropic_skill_id == sid,
            AISkillPackage.visibility == AISkillVisibility.PUBLISHED.value,
        )
        .first()
    )
    if existing:
        return existing
    report = CompatibilityReport(
        runtime_mode="anthropic_native",
        instruction_only=False,
        anthropic_prebuilt=True,
        score=95,
        warnings=["requires_anthropic_provider"],
    )
    pkg = AISkillPackage(
        skill_slug=entry["skill_slug"],
        title=entry["title"],
        description=entry["description"],
        skill_body="",
        source_type=AISkillSourceType.ANTHROPIC_PREBUILT.value,
        anthropic_skill_id=sid,
        compatibility_report=report.to_dict(),
        has_scripts=True,
        visibility=AISkillVisibility.PUBLISHED.value,
        version_label="latest",
        published_at=datetime.utcnow(),
    )
    db.add(pkg)
    db.commit()
    db.refresh(pkg)
    return pkg


def install_anthropic_prebuilt(
    db: Session,
    *,
    business_id: int,
    user_id: int,
    anthropic_skill_id: str,
) -> AISkillInstall:
    pkg = ensure_anthropic_prebuilt_package(db, anthropic_skill_id)
    return install_package(
        db,
        business_id=business_id,
        user_id=user_id,
        package_id=pkg.id,
    )


def moderate_skill_content(
    title: str,
    description: str,
    skill_body: str,
) -> Dict[str, Any]:
    """بررسی سبک محتوا قبل از انتشار (فاز ۳)."""
    from app.services.ai_moderation_service import SpamDetector

    combined = f"{title}\n{description}\n{skill_body}"
    spam = SpamDetector().analyze(combined)
    decision = "approve"
    if spam.get("score", 0) >= 60:
        decision = "review_required"
    if spam.get("score", 0) >= 85:
        decision = "reject"
    return {
        "decision": decision,
        "spam_score": spam.get("score", 0),
        "flags": spam.get("flags", []),
    }


def add_skill_review(
    db: Session,
    *,
    package_id: int,
    user_id: int,
    rating: int,
    comment: Optional[str] = None,
) -> Any:
    from adapters.db.models.ai_skill import AISkillReview

    if rating < 1 or rating > 5:
        raise ValueError("SKILL_REVIEW_RATING_INVALID")
    pkg = db.get(AISkillPackage, package_id)
    if not pkg or pkg.visibility != AISkillVisibility.PUBLISHED.value:
        raise ValueError("SKILL_PACKAGE_NOT_FOUND")
    existing = (
        db.query(AISkillReview)
        .filter(AISkillReview.package_id == package_id, AISkillReview.user_id == user_id)
        .first()
    )
    if existing:
        existing.rating = rating
        existing.comment = (comment or "").strip() or None
    else:
        existing = AISkillReview(
            package_id=package_id,
            user_id=user_id,
            rating=rating,
            comment=(comment or "").strip() or None,
        )
        db.add(existing)
    db.commit()
    db.refresh(existing)
    return existing


def list_skill_reviews(db: Session, package_id: int) -> Tuple[List[Any], float, int]:
    from adapters.db.models.ai_skill import AISkillReview

    rows = (
        db.query(AISkillReview)
        .filter(AISkillReview.package_id == package_id)
        .order_by(AISkillReview.created_at.desc())
        .limit(50)
        .all()
    )
    avg_row = (
        db.query(func.avg(AISkillReview.rating), func.count(AISkillReview.id))
        .filter(AISkillReview.package_id == package_id)
        .first()
    )
    avg = float(avg_row[0] or 0) if avg_row else 0.0
    count = int(avg_row[1] or 0) if avg_row else 0
    return rows, avg, count


def list_pending_packages(db: Session, skip: int = 0, take: int = 50) -> Tuple[List[AISkillPackage], int]:
    q = db.query(AISkillPackage).filter(
        AISkillPackage.visibility == AISkillVisibility.PENDING_REVIEW.value
    )
    total = q.count()
    return q.order_by(AISkillPackage.updated_at.desc()).offset(skip).limit(take).all(), total


def seed_official_skills(db: Session) -> int:
    """درج/به‌روزرسانی مهارت‌های رسمی ERP (idempotent)."""
    from adapters.db.models.ai_skill import AISkillSourceType, AISkillVisibility
    from adapters.db.seed_data.ai_official_skills_seed import (
        OFFICIAL_ERP_SKILLS,
        OFFICIAL_SKILLS_VERSION,
    )
    from app.services.ai.ai_skill_parser import compose_skill_md, parse_skill_md

    changed = 0
    for row in OFFICIAL_ERP_SKILLS:
        md = compose_skill_md(
            skill_slug=row["skill_slug"],
            description=row["description"],
            skill_body=row["skill_body"],
            allowed_tool_names=row.get("allowed_tool_names"),
        )
        parsed = parse_skill_md(md)
        compatibility = _compatibility_for_parsed(parsed)
        fields = _parsed_to_package_fields(
            parsed,
            title=row["title"],
            source_type=AISkillSourceType.HESABIX_NATIVE.value,
            compatibility=compatibility,
        )
        exists = (
            db.query(AISkillPackage)
            .filter(
                AISkillPackage.skill_slug == row["skill_slug"],
                AISkillPackage.is_official == True,  # noqa: E712
            )
            .first()
        )
        if exists:
            exists.title = row["title"]
            exists.description = fields.get("description") or row["description"]
            exists.skill_body = fields.get("skill_body") or row["skill_body"]
            exists.allowed_tool_names = fields.get("allowed_tool_names")
            exists.tags = _normalize_tags(row.get("tags"))
            exists.compatibility_report = compatibility.to_dict()
            exists.version_label = row.get("version_label") or OFFICIAL_SKILLS_VERSION
            exists.changelog = (
                "بازنویسی دستور کار، ابزارهای گزارش استاندارد و عبارت های محرک فارسی."
            )
            changed += 1
            continue
        pkg = AISkillPackage(
            **fields,
            visibility=AISkillVisibility.PUBLISHED.value,
            version_label=row.get("version_label") or OFFICIAL_SKILLS_VERSION,
            tags=_normalize_tags(row.get("tags")),
            is_official=True,
            published_at=datetime.utcnow(),
            changelog="نسخه رسمی اولیه بازنویسی شده.",
        )
        db.add(pkg)
        changed += 1
    if changed:
        db.commit()
    return changed


def publish_to_marketplace(
    db: Session,
    *,
    package_id: int,
    business_id: int,
    user_id: int,
    short_description: Optional[str] = None,
    long_description: Optional[str] = None,
    tags: Any = None,
    version_label: str = "1.0.0",
    changelog: Optional[str] = None,
    price_amount: Optional[float] = None,
    currency_id: Optional[int] = None,
) -> AISkillPackage:
    pkg = (
        db.query(AISkillPackage)
        .filter(
            AISkillPackage.id == package_id,
            AISkillPackage.owner_business_id == business_id,
        )
        .first()
    )
    if not pkg:
        raise ValueError("SKILL_PACKAGE_NOT_FOUND")
    mod = moderate_skill_content(pkg.title, pkg.description, pkg.skill_body)
    if mod.get("decision") == "reject":
        raise ValueError("SKILL_MODERATION_REJECTED")
    pkg.visibility = AISkillVisibility.PENDING_REVIEW.value
    pkg.compatibility_report = {
        **(pkg.compatibility_report or {}),
        "moderation": mod,
    }
    pkg.publisher_user_id = user_id
    pkg.publisher_business_id = business_id
    pkg.short_description = (short_description or pkg.description)[:2000] if short_description or pkg.description else None
    pkg.long_description = (long_description or "").strip() or None
    pkg.tags = _normalize_tags(tags) or pkg.tags
    pkg.version_label = (version_label or "1.0.0").strip()[:64]
    pkg.changelog = (changelog or "").strip() or None
    if price_amount is not None:
        pkg.price_amount = float(price_amount) if float(price_amount) > 0 else None
    if currency_id is not None:
        pkg.currency_id = int(currency_id) if currency_id else None
    elif pkg.price_amount and not pkg.currency_id:
        from app.services.system_settings_service import get_wallet_settings

        settings = get_wallet_settings(db)
        pkg.currency_id = settings.get("wallet_base_currency_id")
    db.commit()
    db.refresh(pkg)
    return pkg


def approve_package_publish(db: Session, package_id: int) -> AISkillPackage:
    """تأیید admin برای انتشار در مارکت‌پلیس."""
    pkg = db.get(AISkillPackage, package_id)
    if not pkg:
        raise ValueError("SKILL_PACKAGE_NOT_FOUND")
    pkg.visibility = AISkillVisibility.PUBLISHED.value
    pkg.published_at = datetime.utcnow()
    db.commit()
    db.refresh(pkg)
    return pkg


def reject_package_publish(
    db: Session,
    package_id: int,
    *,
    reason: str = "",
) -> AISkillPackage:
    pkg = db.get(AISkillPackage, package_id)
    if not pkg:
        raise ValueError("SKILL_PACKAGE_NOT_FOUND")
    pkg.visibility = AISkillVisibility.HIDDEN.value
    report = dict(pkg.compatibility_report or {})
    report["rejection_reason"] = (reason or "").strip() or None
    pkg.compatibility_report = report
    db.commit()
    db.refresh(pkg)
    return pkg


def package_to_dict(
    pkg: AISkillPackage,
    *,
    include_body: bool = False,
    business_id: Optional[int] = None,
    db: Optional[Session] = None,
) -> Dict[str, Any]:
    is_purchased: Optional[bool] = None
    if business_id is not None and db is not None:
        price = pkg.price_amount
        if price is None or price <= 0:
            is_purchased = True
        else:
            is_purchased = _business_has_purchased(db, business_id, pkg.id)
    d: Dict[str, Any] = {
        "id": pkg.id,
        "skill_slug": pkg.skill_slug,
        "title": pkg.title,
        "description": pkg.description,
        "source_type": pkg.source_type,
        "anthropic_skill_id": pkg.anthropic_skill_id,
        "allowed_tool_names": pkg.allowed_tool_names or [],
        "compatibility_report": pkg.compatibility_report,
        "has_scripts": pkg.has_scripts,
        "visibility": pkg.visibility,
        "version_label": pkg.version_label,
        "tags": pkg.tags or [],
        "short_description": pkg.short_description,
        "install_count": pkg.install_count,
        "published_at": pkg.published_at.isoformat() if pkg.published_at else None,
        "price_amount": float(pkg.price_amount) if pkg.price_amount is not None else None,
        "currency_id": pkg.currency_id,
        "is_official": bool(pkg.is_official),
        "source_repo_url": pkg.source_repo_url,
        "is_purchased": is_purchased,
    }
    if include_body:
        d["skill_body"] = pkg.skill_body
        d["bundle_files"] = pkg.bundle_files
    return d


def install_to_dict(inst: AISkillInstall, *, db: Optional[Session] = None) -> Dict[str, Any]:
    pkg = inst.package
    return {
        "id": inst.id,
        "package_id": inst.package_id,
        "business_id": inst.business_id,
        "is_enabled": inst.is_enabled,
        "custom_title": inst.custom_title,
        "package": package_to_dict(pkg, business_id=inst.business_id, db=db) if pkg else None,
    }


def list_owned_packages(
    db: Session,
    business_id: int,
    *,
    skip: int = 0,
    take: int = 50,
) -> tuple[List[AISkillPackage], int]:
    q = db.query(AISkillPackage).filter(AISkillPackage.owner_business_id == business_id)
    total = q.count()
    rows = (
        q.order_by(AISkillPackage.updated_at.desc())
        .offset(max(0, skip))
        .limit(max(1, min(100, take)))
        .all()
    )
    return rows, total


def get_publisher_revenue(
    db: Session,
    business_id: int,
    *,
    skip: int = 0,
    take: int = 20,
) -> Dict[str, Any]:
    from adapters.db.models.ai_skill import AISkillPurchase
    from app.services.system_settings_service import get_marketplace_publisher_share_percent
    from sqlalchemy import func

    pub_filter = AISkillPackage.publisher_business_id == business_id

    agg = (
        db.query(
            func.count(AISkillPurchase.id),
            func.coalesce(func.sum(AISkillPurchase.amount), 0),
            func.coalesce(func.sum(AISkillPurchase.publisher_amount), 0),
            func.coalesce(func.sum(AISkillPurchase.platform_fee), 0),
        )
        .join(AISkillPackage, AISkillPackage.id == AISkillPurchase.package_id)
        .filter(pub_filter)
        .first()
    )
    sales_count = int(agg[0] or 0) if agg else 0
    gross_sales = float(agg[1] or 0) if agg else 0.0
    publisher_earnings = float(agg[2] or 0) if agg else 0.0
    platform_fees = float(agg[3] or 0) if agg else 0.0

    published_count = (
        db.query(func.count(AISkillPackage.id))
        .filter(
            pub_filter,
            AISkillPackage.visibility == AISkillVisibility.PUBLISHED.value,
        )
        .scalar()
        or 0
    )

    q = (
        db.query(AISkillPurchase, AISkillPackage)
        .join(AISkillPackage, AISkillPackage.id == AISkillPurchase.package_id)
        .filter(pub_filter)
        .order_by(AISkillPurchase.created_at.desc())
    )
    total_recent = q.count()
    recent_rows = q.offset(max(0, skip)).limit(max(1, min(100, take))).all()

    recent_sales = []
    for purchase, pkg in recent_rows:
        recent_sales.append(
            {
                "purchase_id": purchase.id,
                "package_id": pkg.id,
                "skill_title": pkg.title,
                "skill_slug": pkg.skill_slug,
                "buyer_business_id": purchase.business_id,
                "amount": float(purchase.amount or 0),
                "publisher_amount": float(purchase.publisher_amount or 0)
                if purchase.publisher_amount is not None
                else None,
                "platform_fee": float(purchase.platform_fee or 0)
                if purchase.platform_fee is not None
                else None,
                "created_at": purchase.created_at.isoformat() if purchase.created_at else None,
            }
        )

    published_packages = (
        db.query(AISkillPackage)
        .filter(pub_filter, AISkillPackage.visibility == AISkillVisibility.PUBLISHED.value)
        .order_by(AISkillPackage.install_count.desc())
        .limit(20)
        .all()
    )

    return {
        "publisher_share_percent": get_marketplace_publisher_share_percent(db),
        "sales_count": sales_count,
        "gross_sales": gross_sales,
        "publisher_earnings": publisher_earnings,
        "platform_fees": platform_fees,
        "published_packages_count": int(published_count),
        "recent_sales": recent_sales,
        "recent_sales_total": total_recent,
        "top_packages": [
            {
                "id": p.id,
                "title": p.title,
                "skill_slug": p.skill_slug,
                "install_count": p.install_count,
                "price_amount": float(p.price_amount) if p.price_amount is not None else None,
            }
            for p in published_packages
        ],
        "skip": skip,
        "take": take,
    }


def _skill_price(pkg: AISkillPackage) -> Decimal:
    return Decimal(str(pkg.price_amount or 0))


def business_can_read_skill_body(
    db: Session,
    pkg: AISkillPackage,
    business_id: int,
) -> bool:
    if pkg.owner_business_id == business_id:
        return True
    installed = (
        db.query(AISkillInstall.id)
        .filter(
            AISkillInstall.business_id == business_id,
            AISkillInstall.package_id == pkg.id,
        )
        .first()
    )
    if installed:
        return True
    if pkg.visibility != AISkillVisibility.PUBLISHED.value:
        return False
    if _skill_price(pkg) <= 0:
        return True
    return _business_has_purchased(db, business_id, pkg.id)


def resolve_skill_package_for_business(
    db: Session,
    business_id: int,
    *,
    package_id: Optional[int] = None,
    skill_slug: Optional[str] = None,
) -> Optional[AISkillPackage]:
    if package_id:
        pkg = db.get(AISkillPackage, int(package_id))
        if not pkg:
            return None
        if business_can_read_skill_body(db, pkg, business_id) or (
            pkg.visibility == AISkillVisibility.PUBLISHED.value
        ):
            return pkg
        return None
    slug = (skill_slug or "").strip().lower()
    if not slug:
        return None
    installed = _installed_skill_by_slug(db, business_id, slug)
    if installed and installed.package:
        return installed.package
    owned = _owned_skill_by_slug(db, business_id, slug)
    if owned:
        return owned
    return (
        db.query(AISkillPackage)
        .filter(
            AISkillPackage.skill_slug == slug,
            AISkillPackage.visibility == AISkillVisibility.PUBLISHED.value,
        )
        .order_by(AISkillPackage.is_official.desc(), AISkillPackage.id.desc())
        .first()
    )


def search_skills_for_business(
    db: Session,
    business_id: int,
    *,
    query: Optional[str] = None,
    take: int = 20,
) -> List[Dict[str, Any]]:
    limit = max(1, min(50, int(take or 20)))
    needle = (query or "").strip()
    like = f"%{needle}%" if needle else None
    seen: Set[int] = set()
    out: List[Dict[str, Any]] = []

    def _match(pkg: AISkillPackage) -> bool:
        if not like:
            return True
        hay = " ".join(
            [
                pkg.skill_slug or "",
                pkg.title or "",
                pkg.description or "",
                pkg.short_description or "",
            ]
        ).lower()
        return needle.lower() in hay

    installs = list_installed(db, business_id, enabled_only=False)
    install_by_pkg = {inst.package_id: inst for inst in installs}
    for inst in installs:
        pkg = inst.package
        if not pkg or pkg.id in seen or not _match(pkg):
            continue
        seen.add(pkg.id)
        out.append(_skill_search_row(db, pkg, business_id, inst))
        if len(out) >= limit:
            return out

    owned_rows, _total = list_owned_packages(db, business_id, skip=0, take=100)
    for pkg in owned_rows:
        if pkg.id in seen or not _match(pkg):
            continue
        seen.add(pkg.id)
        out.append(_skill_search_row(db, pkg, business_id, install_by_pkg.get(pkg.id)))
        if len(out) >= limit:
            return out

    published, _total = list_marketplace_packages(
        db,
        skip=0,
        take=limit,
        search=needle or None,
    )
    for pkg in published:
        if pkg.id in seen:
            continue
        seen.add(pkg.id)
        out.append(_skill_search_row(db, pkg, business_id, install_by_pkg.get(pkg.id)))
        if len(out) >= limit:
            break
    return out


def _skill_search_row(
    db: Session,
    pkg: AISkillPackage,
    business_id: int,
    inst: Optional[AISkillInstall],
) -> Dict[str, Any]:
    price = _skill_price(pkg)
    purchased = price <= 0 or pkg.owner_business_id == business_id or _business_has_purchased(
        db, business_id, pkg.id
    )
    return {
        "package_id": pkg.id,
        "skill_slug": pkg.skill_slug,
        "title": pkg.title,
        "description": (pkg.description or "")[:280],
        "visibility": pkg.visibility,
        "owned": pkg.owner_business_id == business_id,
        "installed": inst is not None,
        "enabled": bool(inst.is_enabled) if inst is not None else False,
        "install_id": inst.id if inst is not None else None,
        "price_amount": float(price),
        "is_purchased": purchased,
        "can_load": business_can_read_skill_body(db, pkg, business_id),
        "is_official": bool(pkg.is_official),
    }


def load_skill_for_business(
    db: Session,
    business_id: int,
    *,
    package_id: Optional[int] = None,
    skill_slug: Optional[str] = None,
    body_limit: int = 12_000,
) -> Dict[str, Any]:
    if not package_id and not (skill_slug or "").strip():
        raise ValueError("SKILL_LOAD_TARGET_REQUIRED")
    pkg = resolve_skill_package_for_business(
        db,
        business_id,
        package_id=package_id,
        skill_slug=skill_slug,
    )
    if not pkg:
        raise ValueError("SKILL_PACKAGE_NOT_FOUND")
    if not business_can_read_skill_body(db, pkg, business_id):
        raise ValueError("SKILL_PURCHASE_REQUIRED")
    inst = (
        db.query(AISkillInstall)
        .filter(
            AISkillInstall.business_id == business_id,
            AISkillInstall.package_id == pkg.id,
        )
        .first()
    )
    body = (pkg.skill_body or "").strip()
    truncated = False
    limit = max(500, int(body_limit or 12_000))
    if len(body) > limit:
        body = body[:limit] + "\n… [مهارت کوتاه شد]"
        truncated = True
    return {
        "package_id": pkg.id,
        "skill_slug": pkg.skill_slug,
        "title": pkg.title,
        "description": pkg.description,
        "skill_body": body,
        "truncated": truncated,
        "allowed_tool_names": list(pkg.allowed_tool_names or []),
        "installed": inst is not None,
        "enabled": bool(inst.is_enabled) if inst is not None else False,
        "install_id": inst.id if inst is not None else None,
        "owned": pkg.owner_business_id == business_id,
        "visibility": pkg.visibility,
        "reuse_ready": bool(inst is not None and inst.is_enabled),
    }
