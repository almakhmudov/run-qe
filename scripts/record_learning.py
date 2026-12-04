#!/usr/bin/env python3
"""Append a dated entry to LEARNINGS.md (newest at the bottom).

Usage
-----
    python record_learning.py --title "cdiaghg failure on a 2-atom cell" \
        --qe 7.5 --what "S matrix not positive definite with 64 ranks and no pools" \
        --fix "use -nk 8 (pools) or diagonalization='cg'" [--file path/to/LEARNINGS.md]

Keep entries concrete: symptom, QE version, cause, fix. Never paste unpublished
results, host names, user names or paths.
"""
from __future__ import annotations

import argparse
import datetime as dt
from pathlib import Path

DEFAULT = Path(__file__).resolve().parent.parent / "LEARNINGS.md"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--title", required=True)
    ap.add_argument("--what", required=True, help="symptom / situation")
    ap.add_argument("--fix", required=True, help="what worked")
    ap.add_argument("--qe", default="", help="QE version(s) concerned")
    ap.add_argument("--file", default=str(DEFAULT))
    a = ap.parse_args(argv)
    p = Path(a.file)
    text = p.read_text() if p.exists() else "# run-qe learnings\n"
    entry = (f"\n### {dt.date.today().isoformat()}: {a.title.strip()}\n"
             + (f"QE: {a.qe}. " if a.qe else "")
             + f"Symptom: {a.what.strip()}\nFix: {a.fix.strip()}\n")
    p.write_text(text.rstrip("\n") + "\n" + entry)
    print(f"PASS appended to {p}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
