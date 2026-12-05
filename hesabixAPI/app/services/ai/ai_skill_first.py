"""Skill-first tool offer: core + activated skill tools + top domains.

Independent 5% canary. Master flag stays False; percent can still enroll.
Does not dump unauthorized core names. Forced tools always survive.
"""
from __future__ import annotations

from typing import AbstractSet, Iterable, List, Optional, Sequence, Set

from app.services.ai.ai_constants import (
    SKILL_FIRST_CANARY_PERCENT,
    SKILL_FIRST_CANARY_SALT,
    SKILL_FIRST_DOMAIN_LIMIT,
    SKILL_FIRST_ENABLED,
    SKILL_FIRST_MAX_TOOLS,
)


def _canary_percent() -> int:
    import os

    from app.services.ai.ai_tool_canary import clamp_rollout_percent

    env_pct = os.getenv("HESABIX_SKILL_FIRST_PERCENT")
    if env_pct is not None and str(env_pct).strip() != "":
        return clamp_rollout_percent(env_pct)
    return clamp_rollout_percent(SKILL_FIRST_CANARY_PERCENT)


def skill_first_allows(
    business_id: Optional[int] = None,
    user_id: Optional[int] = None,
) -> bool:
    """Master flag can force everyone on. Independent percent canary still works when flag is off."""
    if SKILL_FIRST_ENABLED:
        return True
    pct = _canary_percent()
    if pct <= 0 or business_id is None:
        return False
    from app.services.ai.ai_tool_canary import stable_canary_bucket

    bucket = stable_canary_bucket(
        business_id=business_id,
        user_id=user_id,
        salt=SKILL_FIRST_CANARY_SALT,
    )
    return bucket < pct


def compose_skill_first_names(
    *,
    ranked_names: Sequence[str],
    authorized: AbstractSet[str],
    skill_tools: AbstractSet[str],
    user_query: Optional[str],
    history_messages: Optional[List[dict]] = None,
    forced_names: AbstractSet[str] = frozenset(),
    max_tools: int = SKILL_FIRST_MAX_TOOLS,
    domain_limit: int = SKILL_FIRST_DOMAIN_LIMIT,
) -> List[str]:
    """Intersect ranked offer with skill + top domains + authorized core.

    Ranked order is preserved. Unauthorized names never enter the offer.
    """
    from app.services.ai.ai_tool_index import get_tool_index
    from app.services.ai.ai_tool_intent import ranking_intent_domains_ranked

    idx = get_tool_index()
    domains = ranking_intent_domains_ranked(user_query, history_messages)[: max(0, int(domain_limit))]
    domain_tools: Set[str] = set()
    for domain in domains:
        domain_tools |= set(idx.category_tools.get(domain) or ())

    auth = set(authorized)
    eligible = (
        set(idx.core_names)
        | set(skill_tools)
        | domain_tools
        | set(forced_names)
    ) & auth

    cap = max(1, int(max_tools or SKILL_FIRST_MAX_TOOLS))
    out: List[str] = []
    seen: Set[str] = set()

    def _extend(names: Iterable[str]) -> bool:
        for name in names:
            if not name or name not in eligible or name in seen:
                continue
            out.append(name)
            seen.add(name)
            if len(out) >= cap:
                return True
        return False

    if _extend(sorted(n for n in forced_names if n in auth)):
        return out
    if _extend(ranked_names):
        return out
    leftover: List[str] = []
    leftover.extend(n for n in skill_tools if n in auth)
    for domain in domains:
        leftover.extend(sorted(idx.category_tools.get(domain) or ()))
    leftover.extend(sorted(idx.core_names))
    _extend(leftover)
    return out
