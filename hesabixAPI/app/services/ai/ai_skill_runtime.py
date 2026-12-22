"""
Runtime مهارت‌ها — progressive disclosure و فیلتر ابزار (فاز ۱: Portable).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import AbstractSet, Dict, Iterable, List, Optional, Set

from sqlalchemy.orm import Session

from adapters.db.models.ai_skill import AISkillInstall, AISkillPackage, AISkillVisibility
from app.services.ai.ai_skill_service import list_installed

MAX_METADATA_SKILLS = 32
MAX_ACTIVATED_SKILLS = 3
MAX_ACTIVATED_BODY_CHARS = 12_000
SKILL_AGENT_TOOL_NAMES = frozenset(
    {
        "search_ai_skills",
        "load_ai_skill",
        "list_installed_ai_skills",
        "create_native_ai_skill",
        "update_native_ai_skill",
        "install_ai_skill",
    }
)
MAX_QUERY_TOKENS = 48
MAX_SKILL_TOKENS = 96
# Weak overlap still prefers skill tools; body is stuffed only on strong match.
STRONG_SKILL_OVERLAP = 3

_FA_NORMALIZE = str.maketrans(
    {
        "ي": "ی",
        "ك": "ک",
        "ة": "ه",
        "ۀ": "ه",
        "أ": "ا",
        "إ": "ا",
        "آ": "ا",
        "ؤ": "و",
    }
)
_STOPWORDS = frozenset(
    {
        "از",
        "به",
        "با",
        "در",
        "را",
        "که",
        "این",
        "ان",
        "آن",
        "یا",
        "تا",
        "برای",
        "کن",
        "بده",
        "کنم",
        "کند",
        "است",
        "هست",
        "بود",
        "شد",
        "شو",
        "یک",
        "من",
        "ما",
        "تو",
        "او",
        "چی",
        "چه",
        "چقدر",
        "چقد",
        "ببین",
        "نشان",
        "اگر",
        "ولی",
        "اما",
        "هم",
        "می",
        "ها",
        "های",
        "the",
        "and",
        "for",
        "with",
        "from",
        "that",
        "this",
        "use",
        "when",
        "user",
    }
)
_FA_PLURAL_SUFFIXES = ("هایی", "های", "ها", "ان")


@dataclass
class SkillMetadata:
    install_id: int
    package_id: int
    skill_slug: str
    description: str
    allowed_tool_names: List[str]
    source_type: str
    anthropic_skill_id: Optional[str]
    title: str = ""


def _stem_fa(token: str) -> str:
    if not re.search(r"[\u0600-\u06FF]", token):
        return token
    for suffix in _FA_PLURAL_SUFFIXES:
        if token.endswith(suffix) and len(token) - len(suffix) >= 3:
            return token[: -len(suffix)]
    return token


def _tokenize(text: str, *, limit: int = MAX_QUERY_TOKENS) -> List[str]:
    if not text:
        return []
    normalized = text.translate(_FA_NORMALIZE).lower()
    parts = re.findall(r"\w+", normalized, flags=re.UNICODE)
    out: List[str] = []
    seen: Set[str] = set()
    for part in parts:
        if len(part) < 2 or part in _STOPWORDS:
            continue
        stem = _stem_fa(part)
        if len(stem) < 2 or stem in _STOPWORDS or stem in seen:
            continue
        seen.add(stem)
        out.append(stem)
        if len(out) >= limit:
            break
    return out


def _token_hit(query_token: str, skill_tokens: AbstractSet[str]) -> bool:
    if query_token in skill_tokens:
        return True
    if len(query_token) < 5:
        return False
    for skill_token in skill_tokens:
        if len(skill_token) < 5:
            continue
        if query_token.startswith(skill_token) or skill_token.startswith(query_token):
            return True
    return False


def _overlap_count(query_tokens: Iterable[str], skill_tokens: AbstractSet[str]) -> int:
    return sum(1 for token in query_tokens if _token_hit(token, skill_tokens))


def _metadata_from_package(pkg: AISkillPackage, install_id: int) -> SkillMetadata:
    return SkillMetadata(
        install_id=install_id,
        package_id=pkg.id,
        skill_slug=pkg.skill_slug,
        description=pkg.description or "",
        allowed_tool_names=list(pkg.allowed_tool_names or []),
        source_type=pkg.source_type or "portable",
        anthropic_skill_id=pkg.anthropic_skill_id,
        title=pkg.title or "",
    )


def list_enabled_metadata(db: Session, business_id: int) -> List[SkillMetadata]:
    installs = list_installed(db, business_id, enabled_only=False)
    out: List[SkillMetadata] = []
    seen: Set[int] = set()
    disabled: Set[int] = set()
    for inst in installs:
        pkg = inst.package
        if not pkg:
            continue
        if not inst.is_enabled:
            disabled.add(pkg.id)
            continue
        if len(out) >= MAX_METADATA_SKILLS:
            break
        seen.add(pkg.id)
        out.append(_metadata_from_package(pkg, inst.id))

    official = (
        db.query(AISkillPackage)
        .filter(
            AISkillPackage.is_official == True,  # noqa: E712
            AISkillPackage.visibility == AISkillVisibility.PUBLISHED.value,
        )
        .order_by(AISkillPackage.id.asc())
        .all()
    )
    for pkg in official:
        if pkg.id in seen or pkg.id in disabled:
            continue
        if len(out) >= MAX_METADATA_SKILLS:
            break
        seen.add(pkg.id)
        out.append(_metadata_from_package(pkg, 0))
    return out


def skill_overlap_score(user_query: str, meta: SkillMetadata) -> int:
    q_tokens = _tokenize(user_query, limit=MAX_QUERY_TOKENS)
    if not q_tokens and not (user_query or "").strip():
        return 0
    desc_tokens = set(_tokenize(meta.description, limit=MAX_SKILL_TOKENS))
    title_tokens = set(_tokenize(meta.title, limit=MAX_SKILL_TOKENS))
    slug_tokens = set(
        _tokenize(meta.skill_slug.replace("-", " ").replace("_", " "), limit=MAX_SKILL_TOKENS)
    )
    overlap = (
        _overlap_count(q_tokens, desc_tokens)
        + _overlap_count(q_tokens, title_tokens)
        + _overlap_count(q_tokens, slug_tokens) * 2
    )
    slug_l = (meta.skill_slug or "").lower()
    query_l = (user_query or "").translate(_FA_NORMALIZE).lower()
    if slug_l and slug_l in query_l:
        overlap += STRONG_SKILL_OVERLAP
    title_l = (meta.title or "").translate(_FA_NORMALIZE).lower().strip()
    if title_l and title_l in query_l:
        overlap += STRONG_SKILL_OVERLAP
    return overlap


def _skill_token_set(meta: SkillMetadata) -> Set[str]:
    tokens = set(_tokenize(meta.description, limit=MAX_SKILL_TOKENS))
    tokens.update(_tokenize(meta.title, limit=MAX_SKILL_TOKENS))
    tokens.update(
        _tokenize(meta.skill_slug.replace("-", " ").replace("_", " "), limit=MAX_SKILL_TOKENS)
    )
    return tokens


def is_strong_skill_match(
    user_query: str,
    meta: SkillMetadata,
    *,
    forced: bool = False,
) -> bool:
    if forced:
        return True
    score = skill_overlap_score(user_query, meta)
    if score >= STRONG_SKILL_OVERLAP:
        return True
    q_tokens = _tokenize(user_query, limit=MAX_QUERY_TOKENS)
    if not q_tokens:
        return False
    title_tokens = set(_tokenize(meta.title, limit=MAX_SKILL_TOKENS))
    if score >= 2 and any(
        len(token) >= 5 and _token_hit(token, title_tokens) for token in q_tokens
    ):
        return True
    if len(q_tokens) < 2:
        return False
    skill_tokens = _skill_token_set(meta)
    return all(_token_hit(token, skill_tokens) for token in q_tokens)


def select_skills_for_query(
    user_query: str,
    metadata: List[SkillMetadata],
    *,
    forced_slugs: Optional[List[str]] = None,
) -> List[SkillMetadata]:
    if not metadata:
        return []
    if forced_slugs:
        forced = {s.strip().lower() for s in forced_slugs if s}
        return [m for m in metadata if m.skill_slug in forced][:MAX_ACTIVATED_SKILLS]

    scored: List[tuple[int, SkillMetadata]] = []
    for m in metadata:
        overlap = skill_overlap_score(user_query, m)
        if overlap > 0:
            scored.append((overlap, m))

    scored.sort(key=lambda x: -x[0])
    return [m for _, m in scored[:MAX_ACTIVATED_SKILLS]]


def format_skills_operating_prompt() -> str:
    return (
        "\n\n## کار با مهارت‌ها\n"
        "اگر مهارت نصب‌شده با کار فعلی مرتبط است و دستورالعمل کامل آن در بخش مهارت‌های فعال‌شده نیست، "
        "`load_ai_skill` را با همان slug صدا بزن و طبق متن برگشتی عمل کن.\n"
        "اگر مهارت مناسب در فهرست نصب‌شده نیست، `search_ai_skills` را جستجو کن و در صورت مجاز بودن "
        "`load_ai_skill` را اجرا کن.\n"
        "اگر کاربر خواست یک رویه برای گفتگوهای بعدی ذخیره شود، `create_native_ai_skill` را صدا بزن. "
        "این ابزار مهارت را می‌سازد و روی همین کسب‌وکار نصب و فعال می‌کند تا در پیام‌ها و گفتگوهای بعدی "
        "دوباره قابل استفاده باشد.\n"
        "برای اصلاح مهارت بومی همین کسب‌وکار از `update_native_ai_skill` استفاده کن."
    )


def format_skills_metadata_for_prompt(metadata: List[SkillMetadata]) -> str:
    lines = ["\n\n## مهارت‌های فعال (Agent Skills — metadata)", ""]
    if metadata:
        for m in metadata:
            lines.append(f"- **{m.skill_slug}**: {m.description}")
        lines.append(
            "\nفقط مهارت با تطبیق قوی دستورالعمل کامل در بخش بعدی دارد. "
            "برای تطبیق ضعیف فقط از ابزارهای مرتبط مهارت استفاده کن."
        )
    else:
        lines.append("- هیچ مهارت نصب‌شدهٔ فعالی برای این کسب‌وکار نیست.")
    lines.append(format_skills_operating_prompt())
    return "\n".join(lines)


def record_turn_skill_activation(context: Optional[Dict[str, object]], loaded: Dict[str, object]) -> None:
    if not context or not loaded:
        return
    service = context.get("ai_service")
    if service is None:
        return
    slug = str(loaded.get("skill_slug") or "").strip()
    if not slug:
        return
    current = list(getattr(service, "_turn_activated_skills", None) or [])
    if any(str(item.get("slug") or "") == slug for item in current if isinstance(item, dict)):
        return
    current.append(
        {
            "slug": slug,
            "description": str(loaded.get("description") or "")[:180],
        }
    )
    service._turn_activated_skills = current


def format_activated_skills_for_prompt(
    db: Session,
    activated: List[SkillMetadata],
) -> str:
    if not activated:
        return ""
    from adapters.db.models.ai_skill import AISkillPackage

    parts: List[str] = ["\n\n## مهارت‌های فعال‌شده (دستورالعمل)"]
    total = 0
    for m in activated:
        pkg = db.get(AISkillPackage, m.package_id)
        if not pkg or not pkg.skill_body:
            continue
        body = pkg.skill_body.strip()
        budget = MAX_ACTIVATED_BODY_CHARS - total
        if budget <= 0:
            break
        if len(body) > budget:
            body = body[:budget] + "\n… [مهارت کوتاه شد]"
        parts.append(f"\n### مهارت: {m.skill_slug}\n\n{body}")
        total += len(body)
    return "".join(parts)


def collect_allowed_tool_names(
    activated: List[SkillMetadata],
    all_registry_names: AbstractSet[str],
) -> Optional[Set[str]]:
    """اگر مهارت فعال‌شده allowed_tool دارد، intersection با registry."""
    if not activated:
        return None
    names: Set[str] = set()
    for m in activated:
        for t in m.allowed_tool_names:
            if t in all_registry_names:
                names.add(t)
    if not names:
        return None
    return names


def get_runtime_skill_context(
    db: Session,
    business_id: int,
    user_query: str,
    *,
    forced_skill_slugs: Optional[List[str]] = None,
) -> Dict[str, object]:
    metadata = list_enabled_metadata(db, business_id)
    activated = select_skills_for_query(
        user_query, metadata, forced_slugs=forced_skill_slugs
    )
    forced = {s.strip().lower() for s in (forced_skill_slugs or []) if s}
    strong = [
        m
        for m in activated
        if is_strong_skill_match(
            user_query, m, forced=m.skill_slug in forced
        )
    ]
    return {
        "metadata": metadata,
        "activated": activated,
        "strong_activated": strong,
        "metadata_prompt": format_skills_metadata_for_prompt(metadata),
        "operating_prompt": format_skills_operating_prompt(),
        "activated_prompt": format_activated_skills_for_prompt(db, strong),
        "anthropic_skill_ids": [
            m.anthropic_skill_id
            for m in strong
            if m.anthropic_skill_id and m.source_type == "anthropic_prebuilt"
        ],
    }
