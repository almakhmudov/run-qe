#!/usr/bin/env python3
"""Extract machine-readable keyword tables from Quantum ESPRESSO INPUT_*.def files.

The INPUT_*.def files are the Tcl "helpdoc" sources from which QE generates its
INPUT_*.html/.txt documentation. This script parses them with a small Tcl-like
tokeniser (balanced braces, quotes, backslash escapes) and writes one JSON file
per executable and QE version, e.g. ``data/keywords_pw_7.5.json``.

Usage
-----
    python tools/extract_keywords.py --qe-root /path/to/q-e-qe-7.5 --version 7.5 \
        --out data/

    # several versions at once, then a version diff
    python tools/extract_keywords.py --qe-root SRC68 --version 6.8 --out data/
    python tools/extract_keywords.py --qe-root SRC75 --version 7.5 --out data/
    python tools/extract_keywords.py --diff 6.8 7.5 --out data/

Only the standard library is used. The script never executes anything from the
QE tree; it only reads text files.

Output schema (per file)
------------------------
{
  "executable": "pw.x", "version": "7.5", "source": "PW/Doc/INPUT_PW.def",
  "namelists": {"CONTROL": {"calculation": {"type": "CHARACTER",
        "default": "'scf'", "options": ["'scf'", ...], "status": "",
        "dimension": null, "info": "first sentence..."}, ...}, ...},
  "cards": {"ATOMIC_POSITIONS": {"flags": ["alat", "bohr", ...],
        "flag_default": "...", "variables": ["X", "x", ...]}, ...}
}
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

# executable name -> (def file relative to the QE root, short id)
DEF_FILES = {
    "pw": ("PW/Doc/INPUT_PW.def", "pw.x"),
    "ph": ("PHonon/Doc/INPUT_PH.def", "ph.x"),
    "q2r": ("PHonon/Doc/INPUT_Q2R.def", "q2r.x"),
    "matdyn": ("PHonon/Doc/INPUT_MATDYN.def", "matdyn.x"),
    "dynmat": ("PHonon/Doc/INPUT_DYNMAT.def", "dynmat.x"),
    "dos": ("PP/Doc/INPUT_DOS.def", "dos.x"),
    "projwfc": ("PP/Doc/INPUT_PROJWFC.def", "projwfc.x"),
    "bands": ("PP/Doc/INPUT_BANDS.def", "bands.x"),
    "pp": ("PP/Doc/INPUT_PP.def", "pp.x"),
    "hp": ("HP/Doc/INPUT_HP.def", "hp.x"),
    "neb": ("NEB/Doc/INPUT_NEB.def", "neb.x"),
    "pw2wannier90": ("PP/Doc/INPUT_pw2wannier90.def", "pw2wannier90.x"),
}


# --------------------------------------------------------------------------
# Tcl-like tokeniser
# --------------------------------------------------------------------------
class Word(str):
    """A token. ``braced`` is True when it came from a {...} group."""

    braced: bool = False


def _mk(s: str, braced: bool) -> Word:
    w = Word(s)
    w.braced = braced
    return w


def tokenize(text: str) -> list[list[Word]]:
    """Split Tcl-like text into commands (lists of words).

    Commands are separated by newlines or semicolons at nesting depth 0.
    A ``#`` at the start of a command starts a comment to end of line.
    """
    cmds: list[list[Word]] = []
    cur: list[Word] = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c in " \t\r":
            i += 1
            continue
        if c == "\\" and i + 1 < n and text[i + 1] == "\n":
            i += 2
            continue
        if c in "\n;":
            if cur:
                cmds.append(cur)
                cur = []
            i += 1
            continue
        if c == "#" and not cur:
            while i < n and text[i] != "\n":
                i += 1
            continue
        if c == "{":
            depth, j = 1, i + 1
            while j < n and depth:
                if text[j] == "\\":
                    j += 2
                    continue
                if text[j] == "{":
                    depth += 1
                elif text[j] == "}":
                    depth -= 1
                j += 1
            cur.append(_mk(text[i + 1 : j - 1], True))
            i = j
            continue
        if c == '"':
            j = i + 1
            while j < n and text[j] != '"':
                if text[j] == "\\":
                    j += 1
                j += 1
            cur.append(_mk(text[i + 1 : j], False))
            i = j + 1
            continue
        j = i
        buf = []
        while j < n and text[j] not in " \t\r\n;":
            if text[j] == "\\" and j + 1 < n:
                buf.append(text[j + 1])
                j += 2
                continue
            if text[j] in "{}" and buf == []:
                break
            buf.append(text[j])
            j += 1
        if j == i:  # stray brace; skip it
            i += 1
            continue
        cur.append(_mk("".join(buf), False))
        i = j
    if cur:
        cmds.append(cur)
    return cmds


def options_of(words: list[Word]) -> tuple[dict[str, str], Word | None]:
    """Parse ``-opt value`` pairs; return (opts, trailing braced body)."""
    opts: dict[str, str] = {}
    body = None
    k = 0
    while k < len(words):
        w = words[k]
        if w.startswith("-") and not w.braced and k + 1 < len(words):
            opts[w[1:]] = words[k + 1]
            k += 2
            continue
        if w.braced:
            body = w
        k += 1
    return opts, body


def clean(text: str) -> str:
    text = re.sub(r"@(ref|b|i|br|link)\b", "", text)
    text = text.replace("{", "").replace("}", "")
    return re.sub(r"\s+", " ", text).strip()


def first_sentence(text: str, limit: int = 240) -> str:
    t = clean(text)
    m = re.match(r"(.+?[.!?])(\s|$)", t)
    s = m.group(1) if m else t
    return s if len(s) <= limit else s[: limit - 3] + "..."


# --------------------------------------------------------------------------
# Interpreter
# --------------------------------------------------------------------------
class DefParser:
    def __init__(self) -> None:
        self.namelists: dict[str, dict] = {}
        self.cards: dict[str, dict] = {}
        self.tclvars: dict[str, str] = {}

    # attributes of a var body ------------------------------------------------
    def var_attrs(self, body: str) -> dict:
        out = {"default": "", "options": [], "status": "", "info": "", "see": ""}
        info_parts: list[str] = []
        for cmd in tokenize(body):
            head = cmd[0]
            if head == "default" and len(cmd) > 1:
                out["default"] = clean(cmd[1])
            elif head == "status" and len(cmd) > 1:
                out["status"] = clean(cmd[1])
            elif head == "see" and len(cmd) > 1:
                out["see"] = clean(cmd[1])
            elif head == "info" and len(cmd) > 1:
                info_parts.append(cmd[1])
            elif head == "options" and len(cmd) > 1:
                for oc in tokenize(cmd[1]):
                    if oc[0] == "opt":
                        o, b = options_of(oc[1:])
                        val = o.get("val", "")
                        for v in re.split(r"\s*,\s*", val):
                            if v:
                                out["options"].append(clean(v))
                        if b and not info_parts:
                            pass
                    elif oc[0] == "info" and len(oc) > 1 and not info_parts:
                        info_parts.append(oc[1])
        if info_parts:
            out["info"] = first_sentence(info_parts[0])
        return out

    def add_var(self, nl: str, name: str, vtype: str, attrs: dict, dim=None):
        d = self.namelists.setdefault(nl, {})
        if "(" in name:  # e.g. alpha_mix(niter) or irmin(3,n_proj_boxes)
            dim = dim or {"declared": name[name.index("("):]}
            name = name[: name.index("(")]
        entry = {"type": vtype.upper(), **attrs, "dimension": dim}
        if name in d:  # duplicated across choose/when branches: merge
            old = d[name]
            for k, v in entry.items():
                if not old.get(k) and v:
                    old[k] = v
            return
        d[name] = entry

    # namelist body --------------------------------------------------------------
    def walk_namelist(self, nl: str, body: str, inherited: dict | None = None):
        for cmd in tokenize(body):
            head = cmd[0]
            if head == "var" and len(cmd) >= 2:
                opts, b = options_of(cmd[2:])
                attrs = self.var_attrs(b) if b else {
                    "default": "", "options": [], "status": "", "info": "", "see": ""}
                if inherited:
                    for k, v in inherited.items():
                        if not attrs.get(k):
                            attrs[k] = v
                vtype = opts.get("type", (inherited or {}).get("type", ""))
                attrs.pop("type", None)
                self.add_var(nl, cmd[1], vtype, attrs)
            elif head in ("dimension", "multidimension") and len(cmd) >= 2:
                opts, b = options_of(cmd[2:])
                attrs = self.var_attrs(b) if b else {
                    "default": "", "options": [], "status": "", "info": "", "see": ""}
                dim = {"start": opts.get("start", ""), "end": opts.get("end", "")}
                if "indexes" in opts:
                    dim["indexes"] = opts["indexes"]
                self.add_var(nl, cmd[1], opts.get("type", ""), attrs, dim)
            elif head == "vargroup":
                opts, b = options_of(cmd[1:])
                if b is None:
                    continue
                shared = self.var_attrs(b)
                shared["type"] = opts.get("type", "")
                names = [c[1] for c in tokenize(b) if c[0] == "var" and len(c) >= 2]
                for nm in names:
                    a = {k: v for k, v in shared.items() if k != "type"}
                    self.add_var(nl, nm, shared["type"], a)
            elif head == "dimensiongroup":
                opts, b = options_of(cmd[1:])
                if b is None:
                    continue
                shared = self.var_attrs(b)
                names = [c[1] for c in tokenize(b) if c[0] == "dimension" and len(c) >= 2]
                for nm in names:
                    a = {k: v for k, v in shared.items()}
                    self.add_var(nl, nm, opts.get("type", ""), a,
                                 {"start": opts.get("start", ""), "end": opts.get("end", "")})
            elif head in ("group", "choose", "when", "elsewhen", "otherwise",
                          "if", "elseif", "else", "optional", "conditional"):
                _, b = options_of(cmd[1:])
                if b is not None:
                    self.walk_namelist(nl, b, inherited)

    # card body --------------------------------------------------------------------
    def walk_card(self, name: str, body: str, card: dict):
        for cmd in tokenize(body):
            head = cmd[0]
            if head == "set" and len(cmd) >= 3:
                self.tclvars[cmd[1]] = cmd[2]
                continue
            if head == "flag":
                _, b = options_of(cmd[2:])
                if b:
                    for fc in tokenize(b):
                        if fc[0] == "enum" and len(fc) > 1:
                            enum = fc[1]
                            if enum.startswith("$"):
                                enum = self.tclvars.get(enum[1:], "")
                            for f in clean(enum).split("|"):
                                f = f.strip()
                                if f and f not in card["flags"]:
                                    card["flags"].append(f)
                        elif fc[0] == "default" and len(fc) > 1:
                            card["flag_default"] = clean(fc[1])
            elif head in ("col", "var") and len(cmd) >= 2 and not cmd[1].braced:
                nm = cmd[1].split("(")[0]
                if nm not in card["variables"]:
                    card["variables"].append(nm)
            elif head in ("syntax", "table", "line", "rows", "cols", "colgroup",
                          "choose", "when", "elsewhen", "otherwise", "optional",
                          "conditional", "group", "vargroup", "list", "if", "elseif",
                          "else", "linecard", "message", "format"):
                _, b = options_of(cmd[1:])
                if b is not None:
                    self.walk_card(name, b, card)

    # top level ----------------------------------------------------------------------
    def walk_top(self, body: str):
        for cmd in tokenize(body):
            head = cmd[0]
            head = head.lstrip("&")
            if head == "namelist" and len(cmd) >= 2:
                _, b = options_of(cmd[2:])
                self.namelists.setdefault(cmd[1].upper(), {})
                if b:
                    self.walk_namelist(cmd[1].upper(), b)
            elif head == "card" and len(cmd) >= 2:
                _, b = options_of(cmd[2:])
                card = self.cards.setdefault(cmd[1].upper(), {
                    "flags": [], "flag_default": "", "variables": []})
                if b:
                    self.walk_card(cmd[1], b, card)
            elif head in ("input_description", "supercard", "group", "choose", "when",
                          "elsewhen", "otherwise", "optional", "conditional"):
                _, b = options_of(cmd[1:])
                if b is not None:
                    self.walk_top(b)
            elif head == "linecard":
                _, b = options_of(cmd[1:])
                card = self.cards.setdefault("_LINES_", {
                    "flags": [], "flag_default": "", "variables": []})
                if b:
                    self.walk_card("_LINES_", b, card)
            elif head == "set" and len(cmd) >= 3:
                self.tclvars[cmd[1]] = cmd[2]
            elif head in ("var", "dimension", "multidimension", "vargroup"):
                # variables outside any namelist (e.g. bands.x / q2r.x style
                # inputs that document a single namelist implicitly)
                self.walk_namelist("_NONAME_", " ".join(
                    ("{" + w + "}") if w.braced else w for w in cmd))

    def result(self) -> dict:
        return {"namelists": self.namelists, "cards": self.cards}


def parse_def(path: Path) -> dict:
    p = DefParser()
    p.walk_top(path.read_text(errors="replace"))
    return p.result()


def program_name(path: Path) -> str:
    m = re.search(r"-program\s+(\S+)", path.read_text(errors="replace")[:2000])
    return m.group(1) if m else path.stem


# --------------------------------------------------------------------------
# Version diff
# --------------------------------------------------------------------------
def diff_tables(a: dict, b: dict) -> dict:
    out = {"added": [], "removed": [], "default_changed": [], "options_changed": [],
           "type_changed": [], "status_changed": [], "cards_added": [],
           "cards_removed": [], "card_flags_changed": []}
    na, nb = a.get("namelists", {}), b.get("namelists", {})
    for nl in sorted(set(na) | set(nb)):
        va, vb = na.get(nl, {}), nb.get(nl, {})
        for v in sorted(set(vb) - set(va)):
            out["added"].append(f"{nl}.{v}")
        for v in sorted(set(va) - set(vb)):
            out["removed"].append(f"{nl}.{v}")
        for v in sorted(set(va) & set(vb)):
            x, y = va[v], vb[v]
            if norm(x["default"]) != norm(y["default"]):
                out["default_changed"].append(
                    {"name": f"{nl}.{v}", "old": x["default"], "new": y["default"]})
            if sorted(x["options"]) != sorted(y["options"]):
                out["options_changed"].append({
                    "name": f"{nl}.{v}",
                    "added": sorted(set(y["options"]) - set(x["options"])),
                    "removed": sorted(set(x["options"]) - set(y["options"]))})
            if x["type"] != y["type"]:
                out["type_changed"].append(
                    {"name": f"{nl}.{v}", "old": x["type"], "new": y["type"]})
            if norm(x["status"]) != norm(y["status"]):
                out["status_changed"].append(
                    {"name": f"{nl}.{v}", "old": x["status"], "new": y["status"]})
    ca, cb = a.get("cards", {}), b.get("cards", {})
    out["cards_added"] = sorted(set(cb) - set(ca))
    out["cards_removed"] = sorted(set(ca) - set(cb))
    for c in sorted(set(ca) & set(cb)):
        if sorted(ca[c]["flags"]) != sorted(cb[c]["flags"]):
            out["card_flags_changed"].append({
                "card": c,
                "added": sorted(set(cb[c]["flags"]) - set(ca[c]["flags"])),
                "removed": sorted(set(ca[c]["flags"]) - set(cb[c]["flags"]))})
    return out


def norm(s: str) -> str:
    return re.sub(r"\s+", "", s.lower()).replace("d0", "").replace("d-", "e-")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--qe-root", type=Path, help="root of an extracted QE source tree")
    ap.add_argument("--version", help="version label, e.g. 7.5")
    ap.add_argument("--out", type=Path, default=Path("data"))
    ap.add_argument("--only", nargs="*", help="subset of executables (short ids)")
    ap.add_argument("--diff", nargs=2, metavar=("OLD", "NEW"),
                    help="diff existing JSON tables for two versions")
    args = ap.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)

    if args.diff:
        old, new = args.diff
        summary = {}
        for exe in DEF_FILES:
            fa = args.out / f"keywords_{exe}_{old}.json"
            fb = args.out / f"keywords_{exe}_{new}.json"
            if not (fa.exists() and fb.exists()):
                summary[exe] = {"note": "table missing for one version"}
                continue
            summary[exe] = diff_tables(json.loads(fa.read_text()), json.loads(fb.read_text()))
        dst = args.out / f"keywords_diff_{old}_{new}.json"
        dst.write_text(json.dumps(summary, indent=1, sort_keys=True))
        print(f"wrote {dst}")
        return 0

    if not (args.qe_root and args.version):
        ap.error("--qe-root and --version are required unless --diff is given")
    for exe, (rel, prog) in DEF_FILES.items():
        if args.only and exe not in args.only:
            continue
        path = args.qe_root / rel
        if not path.exists():
            print(f"[skip] {exe}: {rel} not present in this version", file=sys.stderr)
            continue
        table = {"executable": program_name(path) or prog, "version": args.version,
                 "source": rel, **parse_def(path)}
        nvar = sum(len(v) for v in table["namelists"].values())
        dst = args.out / f"keywords_{exe}_{args.version}.json"
        dst.write_text(json.dumps(table, indent=1, sort_keys=True))
        print(f"{exe:14s} {args.version}: {len(table['namelists'])} namelists, "
              f"{nvar} variables, {len(table['cards'])} cards -> {dst}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
