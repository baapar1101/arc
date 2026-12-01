"""Remove const from constructor calls that now contain AppLocalizations.of(context)."""
from __future__ import annotations

import sys
from pathlib import Path

from _extract_persian_ui import scan_dart_string

NEEDLE = "AppLocalizations.of(context)"


def matching_paren(src: str, open_idx: int) -> int | None:
    depth = 0
    i = open_idx
    while i < len(src):
        if src[i] in "'\"":
            end = scan_dart_string(src, i)
            if end is None:
                return None
            i = end
            continue
        if src[i] == "(":
            depth += 1
        elif src[i] == ")":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return None


def strip_const(src: str) -> tuple[str, int]:
    out = []
    i = 0
    n = 0
    while i < len(src):
        if src.startswith("const ", i) and (i == 0 or not (src[i - 1].isalnum() or src[i - 1] == "_")):
            j = i + 6
            while j < len(src) and src[j].isspace():
                j += 1
            # constructor name
            k = j
            while k < len(src) and (src[k].isalnum() or src[k] in "._"):
                k += 1
            while k < len(src) and src[k].isspace():
                k += 1
            if k < len(src) and src[k] == "(":
                close = matching_paren(src, k)
                if close is not None and NEEDLE in src[k : close + 1]:
                    out.append(src[i + 6 : close + 1])  # drop const
                    i = close + 1
                    n += 1
                    continue
            if k < len(src) and src[k] == "[":
                close = src.find("]", k)
                # find matching bracket with nesting
                depth = 0
                p = k
                close_b = None
                while p < len(src):
                    if src[p] in "'\"":
                        end = scan_dart_string(src, p)
                        if end is None:
                            break
                        p = end
                        continue
                    if src[p] == "[":
                        depth += 1
                    elif src[p] == "]":
                        depth -= 1
                        if depth == 0:
                            close_b = p
                            break
                    p += 1
                if close_b is not None and NEEDLE in src[k : close_b + 1]:
                    out.append(src[i + 6 : close_b + 1])
                    i = close_b + 1
                    n += 1
                    continue
        out.append(src[i])
        i += 1
    return "".join(out), n


def stringify_int_args(src: str) -> tuple[str, int]:
    """Wrap non-string placeholder args: .docDlgX(foo) where foo is not a string."""
    # targeted known call sites from analyzer
    replacements = [
        ("docDlgP0Transactions(displayEntries.length)", "docDlgP0Transactions('${displayEntries.length}')"),
        ("docDlgInstallmentP0OfInvoiceP1(seq, code)", "docDlgInstallmentP0OfInvoiceP1('$seq', '$code')"),
        ("docDlgPersonP0(widget.personName)", "docDlgPersonP0(widget.personName ?? '')"),
        ("docDlgInstallmentP0(seq)", "docDlgInstallmentP0('$seq')"),
    ]
    n = 0
    for a, b in replacements:
        c = src.count(a)
        if c:
            src = src.replace(a, b)
            n += c
    return src, n


def main() -> None:
    rel = sys.argv[1]
    path = Path(__file__).resolve().parents[1] / "lib" / rel
    src = path.read_text(encoding="utf-8")
    src, n1 = strip_const(src)
    src, n2 = stringify_int_args(src)
    path.write_text(src, encoding="utf-8")
    print(rel, "const_stripped", n1, "args_fixed", n2)


if __name__ == "__main__":
    main()
