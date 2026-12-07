#!/usr/bin/env python3
"""Extract Gradle root messages from the credential-free Android rehearsal log."""
import re
import sys
from pathlib import Path

PATTERN = re.compile(
    r"FAILURE:|What went wrong:|Where:|Caused by:|Error:|error:|Could not|Script compilation errors:|ScriptCompilationException|"
    r"\] > |minimum supported|NoSuchMethodError|(?:^|\]\s+)e: ", re.I
)

def diagnostic(lines):
    matches = [i for i, line in enumerate(lines)
               if PATTERN.search(line) and "\tat " not in line]
    indexes = set()
    # Keep the first and last root diagnostics, even in long Gradle traces.
    for i in matches[:40] + matches[-40:]:
        indexes.update(range(max(0, i-2), min(len(lines), i+5)))
    ordered = sorted(indexes)
    if len(ordered) > 400:
        ordered = ordered[:200] + ordered[-200:]
    return "\n".join([*(lines[i] for i in ordered),
                      "---- final build output ----", *lines[-40:]])

if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Expected one build log")
    lines = Path(sys.argv[1]).read_text(errors="replace").splitlines()
    print(diagnostic(lines))
