#!/usr/bin/env python3
"""Export, translate, and merge a range of bulk non-admin missing keys."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

TOOL = Path(__file__).resolve().parent


def run(cmd: list[str]) -> None:
    print("+", " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True, cwd=TOOL)


def main() -> None:
    start = int(sys.argv[1]) if len(sys.argv) > 1 else 1000
    end = int(sys.argv[2]) if len(sys.argv) > 2 else start + 500
    step = int(sys.argv[3]) if len(sys.argv) > 3 else 500

    for offset in range(start, end, step):
        idx = offset // step
        src = Path(f"/tmp/ps_bulk_{idx}.json")
        out = TOOL / f"ps_bulk_{idx}_strings.json"
        run(
            [
                sys.executable,
                "export_ps_bulk.py",
                "--out",
                str(src),
                "--offset",
                str(offset),
                "--limit",
                str(step),
            ]
        )
        if not src.exists():
            print("no more keys at offset", offset)
            break
        data = json.loads(src.read_text(encoding="utf-8"))
        if not data:
            print("empty slice at offset", offset)
            break
        run(
            [
                sys.executable,
                "translate_en_ps_batch.py",
                "--src",
                str(src),
                "--out",
                str(out),
            ]
        )
        run([sys.executable, "merge_ps_strings.py", str(out)])
        print(f"done offset={offset} count={len(data)}", flush=True)


if __name__ == "__main__":
    main()