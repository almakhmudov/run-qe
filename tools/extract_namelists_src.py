#!/usr/bin/env python3
"""List the variables each QE executable actually reads from its namelists.

Parses Fortran ``NAMELIST /name/ var1, var2, &`` statements in the input
readers of a QE source tree and compares them with the documented keyword
tables produced by ``extract_keywords.py``. Variables that are read but not
documented are reported as "undocumented"; documented variables that the
reader does not declare are reported as "documented_not_read" (often obsolete
or handled elsewhere).

Usage
-----
    python tools/extract_namelists_src.py --qe-root SRC --version 7.5 \
        --tables data/ --out data/undocumented_7.5.json

Standard library only; reads text files and executes nothing.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

# short id -> list of (source file, namelist name in source, namelist name in tables)
READERS = {
    "pw": [("Modules/input_parameters.f90", n, n.upper()) for n in
           ("control", "system", "electrons", "ions", "cell", "fcp", "rism")],
    "ph": [("PHonon/PH/phq_readin.f90", "inputph", "INPUTPH")],
    "q2r": [("PHonon/PH/q2r.f90", "input", "INPUT")],
    "matdyn": [("PHonon/PH/matdyn.f90", "input", "INPUT")],
    "dynmat": [("PHonon/PH/dynmat.f90", "input", "INPUT")],
    "dos": [("PP/src/dos.f90", "dos", "DOS")],
    "projwfc": [("PP/src/projwfc.f90", "projwfc", "PROJWFC")],
    "bands": [("PP/src/bands.f90", "bands", "BANDS")],
    "pp": [("PP/src/postproc.f90", "inputpp", "INPUTPP"),
           ("PP/src/chdens_module.f90", "plot", "PLOT")],
    "hp": [("HP/src/hp_readin.f90", "inputhp", "INPUTHP")],
    "neb": [("NEB/src/path_input_parameters_module.f90", "path", "PATH")],
    "pw2wannier90": [("PP/src/pw2wannier90.f90", "inputpp", "INPUTPP")],
}


def strip_comments(src: str) -> str:
    out = []
    for line in src.splitlines():
        # remove ! comments that are not inside quotes (good enough here)
        q = False
        for i, ch in enumerate(line):
            if ch in "'\"":
                q = not q
            if ch == "!" and not q:
                line = line[:i]
                break
        out.append(line)
    return "\n".join(out)


def namelists_in(path: Path) -> dict[str, list[str]]:
    """Return {namelist_name_lower: [variables]} for every NAMELIST statement."""
    text = strip_comments(path.read_text(errors="replace"))
    text = re.sub(r"&\s*\n\s*&?", " ", text)  # join continuation lines
    found: dict[str, list[str]] = {}
    for m in re.finditer(r"^\s*NAMELIST\s*/\s*(\w+)\s*/(.*)$", text, re.I | re.M):
        name = m.group(1).lower()
        vars_ = [v.strip().lower() for v in m.group(2).split(",") if v.strip()]
        found.setdefault(name, [])
        for v in vars_:
            if v not in found[name]:
                found[name].append(v)
    return found


def compare(qe_root: Path, version: str, tables: Path) -> dict:
    result = {}
    for exe, readers in READERS.items():
        tfile = tables / f"keywords_{exe}_{version}.json"
        documented: dict[str, set[str]] = {}
        if tfile.exists():
            t = json.loads(tfile.read_text())
            for nl, vs in t["namelists"].items():
                documented[nl] = {v.lower() for v in vs}
        entry = {"readers": [], "undocumented": {}, "documented_not_read": {},
                 "has_doc_table": tfile.exists()}
        for rel, nl_src, nl_tab in readers:
            p = qe_root / rel
            if not p.exists():
                entry["readers"].append(f"{rel} (missing)")
                continue
            entry["readers"].append(rel)
            read = set(namelists_in(p).get(nl_src, []))
            if not read:
                continue
            doc = documented.get(nl_tab, set())
            und = sorted(read - doc)
            dnr = sorted(doc - read)
            if und:
                entry["undocumented"][nl_tab] = und
            if dnr and doc:
                entry["documented_not_read"][nl_tab] = dnr
        result[exe] = entry
    return result


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--qe-root", type=Path, required=True)
    ap.add_argument("--version", required=True)
    ap.add_argument("--tables", type=Path, default=Path("data"))
    ap.add_argument("--out", type=Path)
    a = ap.parse_args(argv)
    res = compare(a.qe_root, a.version, a.tables)
    txt = json.dumps(res, indent=1, sort_keys=True)
    if a.out:
        a.out.write_text(txt)
        print(f"wrote {a.out}")
    else:
        print(txt)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
