"""Shared helpers for the run-qe scripts (standard library only, Python 3.10+).

- parse_qe_input(): Fortran-namelist + card parser for QE input files
- detect_executable(): guess which QE program an input belongs to
- load_keywords(): keyword tables generated from INPUT_*.def (data/)
- detect_version(): QE version from an output header or `pw.x -v` text
- load_yaml(): a small YAML-subset reader for config files
- status helpers that print PASS / WARN / FAIL / INFO lines
"""
from __future__ import annotations

import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "data"
SUPPORTED_VERSIONS = ("6.8", "7.5")

# Card names known to the QE programs in scope (upper case).
KNOWN_CARDS = {
    "ATOMIC_SPECIES", "ATOMIC_POSITIONS", "K_POINTS", "ADDITIONAL_K_POINTS",
    "CELL_PARAMETERS", "OCCUPATIONS", "CONSTRAINTS", "ATOMIC_VELOCITIES",
    "ATOMIC_FORCES", "SOLVENTS", "HUBBARD", "REF_CELL_PARAMETERS",
    "AUTOPILOT", "TOTAL_CHARGE", "CLIMBING_IMAGES",
}
# neb.x separators inside the engine input: not cards, but they end the card before them.
NEB_MARKERS = {"BEGIN_POSITIONS", "END_POSITIONS", "FIRST_IMAGE", "INTERMEDIATE_IMAGE",
               "LAST_IMAGE"}


# --------------------------------------------------------------------------
# Input parsing
# --------------------------------------------------------------------------
def _strip_comment(line: str) -> str:
    """Remove a '!' comment that is not inside quotes."""
    quote = None
    for i, ch in enumerate(line):
        if quote:
            if ch == quote:
                quote = None
        elif ch in "'\"":
            quote = ch
        elif ch == "!":
            return line[:i]
    return line


_KEY_RE = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)\s*(\([^)=]*\))?\s*=")


def _split_assignments(body: str) -> list[tuple[str, str, str]]:
    """Split a namelist body into (name, index, raw value) triples."""
    out = []
    # Blank out quoted strings so '=' inside quotes is not taken as a key.
    masked = re.sub(r"'[^']*'|\"[^\"]*\"", lambda m: "#" * len(m.group(0)), body)
    matches = list(_KEY_RE.finditer(masked))
    for i, m in enumerate(matches):
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(body)
        raw = body[start:end].strip().rstrip(",").strip()
        idx = (m.group(2) or "").replace(" ", "")
        out.append((m.group(1), idx, raw))
    return out


def normalise_value(raw: str):
    """Convert a Fortran namelist value to a Python value (best effort)."""
    v = raw.strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"":
        return v[1:-1]
    low = v.lower()
    if low in (".true.", "t", ".t.", "true"):
        return True
    if low in (".false.", "f", ".f.", "false"):
        return False
    num = low.replace("d", "e")
    try:
        if re.fullmatch(r"[+-]?\d+", num):
            return int(num)
        return float(num)
    except ValueError:
        return v


def parse_qe_input(text: str) -> dict:
    """Parse a QE input into namelists and cards.

    Returns {"title": str|None, "namelists": {NAME: {key: {"raw":..,
    "value":.., "index":.., "line":..}}}, "namelist_order": [...],
    "cards": [{"name", "option", "lines", "line"}], "blocks": {...},
    "problems": [str]}. Keys are stored lower case; an indexed key such as
    celldm(1) is stored under "celldm(1)" and its base name is "celldm".
    neb.x BEGIN_*/END_* blocks are split into "blocks" and parsed separately.
    """
    if re.search(r"^\s*BEGIN\s*$", text, re.M | re.I) or re.search(
            r"^\s*BEGIN_PATH_INPUT", text, re.M | re.I):
        return _parse_neb(text)
    result = {"title": None, "namelists": {}, "namelist_order": [], "cards": [],
              "blocks": {}, "problems": []}
    lines = text.replace("\r\n", "\n").split("\n")
    if "\t" in text:
        result["problems"].append("input contains TAB characters (QE docs: use plain ASCII)")
    if "\r" in text:
        result["problems"].append("input has Windows CRLF line endings")
    if any(ord(c) > 127 for c in text):
        result["problems"].append("input contains non-ASCII characters (curly quotes?)")
    i, n = 0, len(lines)
    seen_namelist = False
    while i < n:
        line = _strip_comment(lines[i]).strip()
        if not line or line.startswith("#"):
            i += 1
            continue
        if line.startswith("&"):
            seen_namelist = True
            name = line[1:].split()[0].upper() if len(line) > 1 else ""
            body_parts, rest = [], line[1 + len(name):]
            start_line = i + 1
            closed = False
            while True:
                seg = _strip_comment(rest)
                if re.search(r"(^|\s|,)/\s*$", seg.strip()) or seg.strip() == "/":
                    body_parts.append(re.sub(r"/\s*$", "", seg.strip()))
                    closed = True
                    break
                body_parts.append(seg)
                i += 1
                if i >= n:
                    break
                rest = lines[i]
            if not closed:
                result["problems"].append(f"namelist &{name} is not closed with '/'")
            entries = result["namelists"].setdefault(name, {})
            if name not in result["namelist_order"]:
                result["namelist_order"].append(name)
            else:
                result["problems"].append(f"namelist &{name} appears twice")
            for key, idx, raw in _split_assignments("\n".join(body_parts)):
                k = (key + idx).lower()
                if k in entries:
                    result["problems"].append(f"&{name}: '{k}' set twice")
                entries[k] = {"raw": raw, "value": normalise_value(raw),
                              "index": idx, "base": key.lower(), "line": start_line}
            i += 1
            continue
        if not seen_namelist and result["title"] is None:
            # ph.x / some codes take a title line before the namelist
            result["title"] = line
            i += 1
            continue
        word = line.split()[0].upper()
        if word in NEB_MARKERS:
            result.setdefault("neb_markers", []).append(word)
            i += 1
            continue
        m = re.match(r"([A-Za-z_]+)\s*[\({]?\s*([^)}]*)[)}]?", line)
        if word in KNOWN_CARDS or (word.isupper() and word.isalpha() and len(word) > 3
                                   and word.replace("_", "").isalpha()):
            option = ""
            if m and m.group(1).upper() == word:
                option = m.group(2).strip()
            card = {"name": word, "option": option.lower(), "lines": [], "line": i + 1}
            i += 1
            while i < n:
                nxt = _strip_comment(lines[i]).strip()
                if nxt and nxt.split()[0].upper() in KNOWN_CARDS | NEB_MARKERS:
                    break
                if nxt and not nxt.startswith("#"):
                    card["lines"].append(nxt)
                i += 1
            result["cards"].append(card)
            continue
        # free-format lines after the namelists (q-points in ph.x, q2r grid ...)
        result.setdefault("trailing", []).append(line)
        i += 1
    return result


def _parse_neb(text: str) -> dict:
    blocks = {}
    for m in re.finditer(r"BEGIN_(\w+)\s*\n(.*?)\n\s*END_\1", text, re.S | re.I):
        blocks[m.group(1).upper()] = m.group(2)
    path = parse_qe_input(blocks.get("PATH_INPUT", "")) if "PATH_INPUT" in blocks else None
    engine = parse_qe_input(blocks.get("ENGINE_INPUT", "")) if "ENGINE_INPUT" in blocks else None
    res = {"title": None, "namelists": {}, "namelist_order": [], "cards": [],
           "blocks": blocks, "problems": [], "neb": True,
           "engine": engine}
    if path:
        res["namelists"].update(path["namelists"])
        res["namelist_order"] += path["namelist_order"]
        res["problems"] += path["problems"]
    if not engine:
        res["problems"].append("neb.x input without BEGIN_ENGINE_INPUT ... END_ENGINE_INPUT")
    return res


def get(parsed: dict, namelist: str, key: str, default=None):
    """Value of key (lower case, base name or with index) in a namelist."""
    nl = parsed["namelists"].get(namelist.upper(), {})
    if key.lower() in nl:
        return nl[key.lower()]["value"]
    return default


def values_by_base(parsed: dict, namelist: str, base: str) -> dict:
    nl = parsed["namelists"].get(namelist.upper(), {})
    return {k: v["value"] for k, v in nl.items() if v["base"] == base.lower()}


def card(parsed: dict, name: str):
    for c in parsed["cards"]:
        if c["name"] == name.upper():
            return c
    return None


# --------------------------------------------------------------------------
# Executable detection and keyword tables
# --------------------------------------------------------------------------
EXECUTABLES = ("pw", "ph", "q2r", "matdyn", "dynmat", "dos", "projwfc", "bands",
               "pp", "hp", "neb", "pw2wannier90")


def load_keywords(exe: str, version: str) -> dict | None:
    f = DATA / f"keywords_{exe}_{version}.json"
    if not f.exists():
        return None
    return json.loads(f.read_text())


def load_undocumented(version: str) -> dict:
    f = DATA / f"undocumented_{version}.json"
    return json.loads(f.read_text()) if f.exists() else {}


def detect_executable(parsed: dict) -> str | None:
    """Guess the program from namelist names and keys."""
    if parsed.get("neb"):
        return "neb"
    names = set(parsed["namelists"])
    if {"CONTROL", "SYSTEM"} & names:
        return "pw"
    if "INPUTPH" in names:
        return "ph"
    if "INPUTHP" in names:
        return "hp"
    if "PROJWFC" in names:
        return "projwfc"
    if "DOS" in names:
        return "dos"
    if "BANDS" in names:
        return "bands"
    if "PATH" in names:
        return "neb"
    if "INPUTPP" in names:
        keys = set(parsed["namelists"]["INPUTPP"])
        w90 = {"seedname", "write_mmn", "write_amn", "write_unk", "wan_mode",
               "scdm_proj", "write_spn", "atom_proj"}
        if keys & w90:
            return "pw2wannier90"
        if keys & {"plot_num", "filplot"} or "PLOT" in names:
            return "pp"
        return "pp"
    if "INPUT" in names:
        keys = {v["base"] for v in parsed["namelists"]["INPUT"].values()}
        if keys & {"prefix", "outdir", "verbosity"}:   # dvscf_q2r.x, not in scope
            return None
        if "flfrc" in keys and "fildyn" in keys:
            return "q2r"
        if "flfrc" in keys or keys & {"q_in_band_form", "dos", "flfrq", "nk1"}:
            return "matdyn"
        if "fildyn" in keys:
            return "dynmat"
    return None


def detect_version(text: str) -> str | None:
    """QE version from an output header ('Program PWSCF v.7.5 starts ...')."""
    m = re.search(r"Program\s+\S+\s+v\.?\s*(\d+\.\d+(?:\.\d+)?)", text)
    if m:
        return m.group(1)
    m = re.search(r"\bv\.(\d+\.\d+(?:\.\d+)?)", text)
    return m.group(1) if m else None


def nearest_supported(version: str | None) -> str:
    """Map a detected version to the keyword table to use (6.8 or 7.5)."""
    if not version:
        return "7.5"
    try:
        major, minor = (int(x) for x in version.split(".")[:2])
    except ValueError:
        return "7.5"
    return "6.8" if (major, minor) < (7, 0) else "7.5"


# --------------------------------------------------------------------------
# YAML subset (config files)
# --------------------------------------------------------------------------
def _scalar(text: str):
    t = text.strip()
    if t == "" or t in ("~", "null", "None"):
        return None
    if len(t) >= 2 and t[0] == t[-1] and t[0] in "'\"":
        return t[1:-1]
    if t.lower() in ("true", "yes", "on"):
        return True
    if t.lower() in ("false", "no", "off"):
        return False
    if t.startswith("[") and t.endswith("]"):
        inner = t[1:-1].strip()
        return [_scalar(x) for x in inner.split(",")] if inner else []
    try:
        return int(t)
    except ValueError:
        pass
    try:
        return float(t)
    except ValueError:
        return t


def load_yaml(text: str) -> dict:
    """Read the YAML subset used by config.example.yaml.

    Supports nested mappings by indentation, inline [a, b] lists (block
    '- item' lists are converted to inline lists by load_yaml_lists), quoted strings, numbers, booleans, null and
    '#' comments. Not a general YAML parser.
    """
    root: dict = {}
    stack: list[tuple[int, object]] = [(-1, root)]
    pending_key: list = [None]
    for raw in text.splitlines():
        line = re.sub(r"\s+#.*$", "", raw) if "#" in raw else raw
        if line.strip().startswith("#") or not line.strip():
            continue
        indent = len(line) - len(line.lstrip(" "))
        content = line.strip()
        while stack and indent <= stack[-1][0]:
            stack.pop()
        parent = stack[-1][1]
        if content.startswith("- "):
            item = _scalar(content[2:])
            if isinstance(parent, list):
                parent.append(item)
            elif isinstance(parent, dict) and pending_key[0] is not None:
                lst = parent.setdefault(pending_key[0], [])
                if not isinstance(lst, list):
                    lst = parent[pending_key[0]] = []
                lst.append(item)
            continue
        if ":" not in content:
            raise ValueError(f"cannot parse config line: {raw!r}")
        key, _, val = content.partition(":")
        key = key.strip().strip("'\"")
        if not isinstance(parent, dict):
            raise ValueError(f"bad nesting at line: {raw!r}")
        if val.strip() == "":
            child: dict = {}
            parent[key] = child
            stack.append((indent, child))
            pending_key[0] = None
        else:
            parent[key] = _scalar(val)
    return root


def load_config(path: str | Path | None) -> dict:
    if not path:
        return {}
    p = Path(path)
    text = p.read_text()
    if p.suffix == ".json":
        return json.loads(text)
    return load_yaml_lists(text)


def load_yaml_lists(text: str) -> dict:
    """load_yaml with support for '- item' lists under a 'key:' line."""
    lines = text.splitlines()
    out_lines = []
    # Convert block lists into inline lists: key:\n  - a\n  - b  ->  key: [a, b]
    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = re.sub(r"\s+#.*$", "", line).rstrip()
        if stripped.endswith(":") and not stripped.strip().startswith("-"):
            j = i + 1
            items = []
            while j < len(lines):
                nxt = re.sub(r"\s+#.*$", "", lines[j]).strip()
                if not nxt or nxt.startswith("#"):
                    j += 1
                    continue
                if nxt.startswith("- "):
                    items.append(nxt[2:].strip())
                    j += 1
                    continue
                break
            if items:
                quoted = ", ".join(
                    x if (x[:1] in "'\"") else "'" + x.replace("'", "") + "'"
                    for x in items)
                out_lines.append(f"{stripped} [{quoted}]")
                i = j
                continue
        out_lines.append(line)
        i += 1
    return load_yaml("\n".join(out_lines))


# --------------------------------------------------------------------------
# Reporting
# --------------------------------------------------------------------------
class Report:
    """Collects PASS/WARN/FAIL/INFO lines and the overall exit status."""

    ORDER = {"PASS": 0, "INFO": 0, "WARN": 1, "FAIL": 2}

    def __init__(self) -> None:
        self.items: list[tuple[str, str]] = []

    def add(self, level: str, msg: str) -> None:
        self.items.append((level, msg))

    def worst(self) -> str:
        worst = max((self.ORDER[lvl] for lvl, _ in self.items), default=0)
        return {0: "PASS", 1: "WARN", 2: "FAIL"}[worst]

    def exit_code(self) -> int:
        return 1 if self.worst() == "FAIL" else 0

    def text(self) -> str:
        return "\n".join(f"{lvl:4s} {msg}" for lvl, msg in self.items)

    def as_dict(self) -> dict:
        return {"status": self.worst(),
                "items": [{"level": l, "message": m} for l, m in self.items]}
