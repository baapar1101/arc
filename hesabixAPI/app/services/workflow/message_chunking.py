"""تقسیم متن بلند برای کانال‌هایی با سقف طول پیام."""

from __future__ import annotations

from typing import List

MESSENGER_TEXT_LIMIT = 4000


def split_messenger_text(text: str, limit: int = MESSENGER_TEXT_LIMIT) -> List[str]:
    """متن را به تکه‌های حداکثر `limit` نویسه تقسیم می‌کند و مرز خط/فاصله را ترجیح می‌دهد."""
    raw = "" if text is None else str(text)
    if not raw:
        return []
    cap = max(1, int(limit))
    if len(raw) <= cap:
        return [raw]

    chunks: List[str] = []
    remaining = raw
    while remaining:
        if len(remaining) <= cap:
            chunks.append(remaining)
            break
        window = remaining[:cap]
        cut = window.rfind("\n")
        if cut < cap // 2:
            cut = window.rfind(" ")
        if cut < cap // 2:
            cut = cap
        piece = remaining[:cut].rstrip()
        if not piece:
            piece = remaining[:cap]
            cut = cap
        chunks.append(piece)
        remaining = remaining[cut:].lstrip("\n")
    return chunks
