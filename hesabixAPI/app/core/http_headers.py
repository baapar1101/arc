"""HTTP header helpers that stay valid latin-1 (RFC 5987 filenames)."""
from __future__ import annotations

import re
from urllib.parse import quote


def content_disposition(filename: str, disposition: str = "attachment") -> str:
    """Build Content-Disposition with ASCII fallback + UTF-8 filename*."""
    name = (filename or "file").replace("\r", "").replace("\n", "").strip() or "file"
    kind = "inline" if str(disposition).lower() == "inline" else "attachment"
    ascii_fallback = re.sub(r"[^\x20-\x7e]", "_", name).replace('"', "'") or "file"
    encoded = quote(name, safe="")
    if encoded == name:
        return f'{kind}; filename="{ascii_fallback}"'
    return f"{kind}; filename=\"{ascii_fallback}\"; filename*=UTF-8''{encoded}"
