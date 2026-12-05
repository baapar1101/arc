"""Recover ARB keys from git diffs of adminTx -> AppLocalizations conversions."""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from _extract_persian_ui import parse_value
from _convert_admin_tx import append_arb, icu, parse_call_args

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "lib"
EN_PATH = LIB / "l10n" / "app_en.arb"
FA_PATH = LIB / "l10n" / "app_fa.arb"
REPO = ROOT.parents[1]  # d:\hesabixArc
KEY_RE = re.compile(r"AppLocalizations\.of\((?:context|pageContext)\)\.(\w+)")


def git_diff_u0(rel_from_repo: str) -> str:
    p = subprocess.run(
        ["git", "diff", "-U0", "--", rel_from_repo],
        cwd=REPO,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return p.stdout


def extract_calls(block: str) -> list[tuple[str, str, str]]:
    """Return (ctx, fa_expr, en_expr) for adminTx calls in a source snippet."""
    out = []
    i = 0
    while True:
        hit = block.find("adminTx(", i)
        if hit < 0:
            break
        parsed = parse_call_args(block, hit + 7)
        if parsed is None:
            i = hit + 8
            continue
        args, end = parsed
        if len(args) >= 3:
            out.append((args[0], args[1], args[2]))
        i = end
    return out


def main() -> None:
    en = json.loads(EN_PATH.read_text(encoding="utf-8"))
    fa = json.loads(FA_PATH.read_text(encoding="utf-8"))
    new_en: dict[str, object] = {}
    new_fa: dict[str, object] = {}
    files = sorted((LIB / "pages").rglob("*.dart"))
    recovered = 0
    skipped = 0
    for path in files:
        rel_repo = path.relative_to(REPO).as_posix()
        diff = git_diff_u0(rel_repo)
        if "adminTx(" not in diff:
            continue
        minus = []
        plus = []
        for line in diff.splitlines():
            if line.startswith("---") or line.startswith("+++"):
                continue
            if line.startswith("-"):
                minus.append(line[1:])
            elif line.startswith("+"):
                plus.append(line[1:])
        minus_src = "\n".join(minus)
        plus_src = "\n".join(plus)
        calls = extract_calls(minus_src)
        keys = KEY_RE.findall(plus_src)
        # Walk plus_src for keys in order; walk calls in order. Unwraps have AppLocalizations on both sides.
        plus_keys_only = []
        i = 0
        while True:
            m = KEY_RE.search(plus_src, i)
            if not m:
                break
            plus_keys_only.append(m.group(1))
            i = m.end()
        # Pair calls that are string-literal FA with the next unused plus key that isn't already in fa_expr
        key_i = 0
        for ctx, fa_expr, en_expr in calls:
            if fa_expr.startswith("AppLocalizations."):
                skipped += 1
                # that plus key is unwrap; consume one matching key
                inner = KEY_RE.search(fa_expr)
                if inner and key_i < len(plus_keys_only) and plus_keys_only[key_i] == inner.group(1):
                    key_i += 1
                continue
            fa_parsed = parse_value(fa_expr) if fa_expr[:1] in "'\"" else None
            en_parsed = parse_value(en_expr) if en_expr[:1] in "'\"" else None
            if not fa_parsed or not en_parsed:
                skipped += 1
                continue
            if key_i >= len(plus_keys_only):
                skipped += 1
                continue
            key = plus_keys_only[key_i]
            key_i += 1
            if key in en and not key.startswith("@"):
                # already present
                continue
            fa_text, fa_ph = fa_parsed
            en_text, en_ph = en_parsed
            if key in new_en:
                continue
            new_en[key] = icu(en_text)
            new_fa[key] = icu(fa_text)
            ph = fa_ph or en_ph
            if ph:
                meta = {"placeholders": {name: {"type": "String"} for name, _ in ph}}
                new_en[f"@{key}"] = meta
                new_fa[f"@{key}"] = meta
            recovered += 1
        print(path.relative_to(LIB).as_posix(), "calls", len(calls), "plus_keys", len(plus_keys_only), "new", recovered)
    append_arb(EN_PATH, new_en)
    append_arb(FA_PATH, new_fa)
    print("recovered", recovered, "skipped", skipped, "new_keys", len([k for k in new_en if not str(k).startswith("@")]))


if __name__ == "__main__":
    main()
