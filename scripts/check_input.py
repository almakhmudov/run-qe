#!/usr/bin/env python3
"""Pre-flight check of a Quantum ESPRESSO input file for QE 6.8 or 7.5.

Validates namelists and keywords against the tables generated from the
INPUT_*.def files of the chosen version (data/keywords_<exe>_<version>.json),
flags keywords that were added, removed or made obsolete between 6.8 and 7.5,
values outside the documented options, and common pw.x consistency errors
that make QE stop at start-up.

Usage
-----
    python check_input.py scf.in --version 7.5
    python check_input.py scf.in --qe-output old_run.out      # version from header
    python check_input.py ph.in --exe ph --version 6.8 --json
    python check_input.py scf.in --version 7.5 --pseudo-dir ~/pseudo   # adds UPF checks

Exit status 1 if any FAIL. Lines are prefixed PASS / INFO / WARN / FAIL.
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import qeio  # noqa: E402

HYBRIDS = ("pbe0", "hse", "b3lyp", "x3lyp", "gaupbe", "gau-pbe", "b86bpbex",
           "bhahlyp", "hf", "pbe0-d", "vdw-df-cx0", "vdw-df-cx0p", "vdw-df-ahcx",
           "vdw-df2-ahbr", "vdw-df-c09x0", "sogga", "hse-d")
OBSOLETE_HUBBARD_7 = ("lda_plus_u", "lda_plus_u_kind", "u_projection_type",
                      "hubbard_u", "hubbard_j", "hubbard_j0", "hubbard_v",
                      "hubbard_alpha", "hubbard_beta", "hubbard_parameters",
                      "hubbard_u_back", "backall", "lback", "l1back",
                      "hubbard_alpha_back")
# Option values documented but rejected by the code (found in the source).
REJECTED_VALUES = {
    ("7.5", "ELECTRONS", "diagonalization", "ppcg"):
        "PPCG diagonalization not supported anymore (PW/src/input.f90, 7.5)",
}


def _clean(v) -> str:
    return str(v).strip().strip("'\"").lower()


def _opt_set(options: list[str]) -> set[str]:
    out = set()
    for o in options:
        o = o.strip()
        if "=" in o:            # "dftd3_version = 3" style
            o = o.split("=", 1)[1]
        out.add(_clean(o))
    return out


def check_keywords(parsed, exe, version, rep: qeio.Report):
    table = qeio.load_keywords(exe, version)
    other = "6.8" if version == "7.5" else "7.5"
    table_other = qeio.load_keywords(exe, other)
    undoc = qeio.load_undocumented(version).get(exe, {}).get("undocumented", {})
    if table is None:
        if exe == "pw2wannier90" and version == "6.8":
            src = qeio.load_undocumented("6.8").get("pw2wannier90", {})
            known = set(src.get("undocumented", {}).get("INPUTPP", []))
            for k, ent in parsed["namelists"].get("INPUTPP", {}).items():
                if ent["base"] not in known:
                    rep.add("FAIL", f"&INPUTPP: '{ent['base']}' is not read by pw2wannier90.x 6.8"
                            + _hint(ent["base"], known))
            rep.add("INFO", "pw2wannier90.x 6.8 has no INPUT_*.def; checked against the "
                    "Fortran NAMELIST in PP/src/pw2wannier90.f90")
            return
        rep.add("WARN", f"no keyword table for {exe}.x {version}; keyword check skipped")
        return
    nls = table["namelists"]
    for name, entries in parsed["namelists"].items():
        tname = name if name in nls else ("_NONAME_" if "_NONAME_" in nls else None)
        if tname is None:
            if table_other and name in table_other["namelists"]:
                rep.add("FAIL", f"namelist &{name} does not exist in {exe}.x {version} "
                        f"(it exists in {other})")
            else:
                rep.add("FAIL", f"unknown namelist &{name} for {exe}.x "
                        f"(known: {', '.join(sorted(nls))})")
            continue
        known = nls[tname]
        known_lower = {k.lower(): k for k in known}
        for key, ent in entries.items():
            base = ent["base"]
            if exe == "pw" and version == "7.5" and base in OBSOLETE_HUBBARD_7:
                rep.add("FAIL", f"&{name}: '{base}' is obsolete since QE 7.1 and makes pw.x "
                        "7.5 stop ('DFT+Hubbard input syntax has changed since v7.1'). "
                        "Use the HUBBARD card, e.g. 'HUBBARD (ortho-atomic)' / 'U Fe-3d 4.0'")
                continue
            if base not in known_lower:
                hidden = [n for n, vs in undoc.items() if base in vs]
                if hidden:
                    rep.add("WARN", f"&{name}: '{base}' is read by {exe}.x {version} but not "
                            "documented (often a CP-only or developer switch that pw.x "
                            "ignores); check that you really need it")
                    continue
                if table_other:
                    for oname, overs in table_other["namelists"].items():
                        if base in {k.lower() for k in overs}:
                            when = "added in" if version == "6.8" else "removed before"
                            rep.add("FAIL", f"&{name}: '{base}' is not a {exe}.x {version} "
                                    f"keyword ({when} 7.5; documented in {other})")
                            break
                    else:
                        rep.add("FAIL", f"&{name}: unknown keyword '{base}'"
                                + _hint(base, known_lower))
                else:
                    rep.add("FAIL", f"&{name}: unknown keyword '{base}'" + _hint(base, known_lower))
                continue
            spec = known[known_lower[base]]
            _check_value(name, base, ent, spec, exe, version, rep)
    # cards
    cards = table.get("cards", {})
    for c in parsed["cards"]:
        if c["name"] in ("AUTOPILOT",):
            continue
        if cards and c["name"] not in cards:
            if table_other and c["name"] in table_other.get("cards", {}):
                rep.add("FAIL", f"card {c['name']} is not available in {exe}.x {version} "
                        f"(it exists in {other})")
            elif exe == "pw":
                rep.add("FAIL", f"unknown card {c['name']} (line {c['line']})")
            continue
        spec = cards.get(c["name"])
        if spec and spec["flags"] and c["option"]:
            opt = c["option"].strip().lower()
            flags = {f.lower() for f in spec["flags"]}
            if opt not in flags:
                rep.add("FAIL", f"card {c['name']} option '{opt}' not allowed "
                        f"({' | '.join(spec['flags'])})")


def _hint(word, candidates) -> str:
    near = difflib.get_close_matches(word, list(candidates), n=2, cutoff=0.75)
    return f" (did you mean {', '.join(near)}?)" if near else ""


def _check_value(nl, key, ent, spec, exe, version, rep):
    value = ent["value"]
    rej = REJECTED_VALUES.get((version, nl, key, _clean(value)))
    if rej:
        rep.add("FAIL", f"&{nl}: {key} = {ent['raw']} is documented but rejected: {rej}")
        return
    vtype = (spec.get("type") or "").upper()
    if vtype == "LOGICAL" and not isinstance(value, bool):
        rep.add("FAIL", f"&{nl}: {key} must be .true./.false. (got {ent['raw']})")
    elif vtype == "INTEGER" and not isinstance(value, int) or (
            vtype == "INTEGER" and isinstance(value, bool)):
        rep.add("FAIL", f"&{nl}: {key} must be an integer (got {ent['raw']})")
    elif vtype == "REAL" and (isinstance(value, bool) or not isinstance(value, (int, float))):
        rep.add("FAIL", f"&{nl}: {key} must be a real number (got {ent['raw']})")
    elif vtype == "CHARACTER" and spec.get("options"):
        opts = _opt_set(spec["options"])
        canon = lambda x: x.replace("-", "_")  # noqa: E731
        if opts and canon(_clean(value)) not in {canon(o) for o in opts} \
                and not any(" " in o for o in opts):
            rep.add("WARN", f"&{nl}: {key} = {ent['raw']} is not one of the documented "
                    f"values ({', '.join(sorted(opts))}); the code may accept an alias, "
                    "but check the spelling")
    if spec.get("status") and re.search(r"obsolete|not used|deprecated|no longer",
                                         spec["status"], re.I):
        rep.add("WARN", f"&{nl}: {key} status: {spec['status']}")
    elif re.match(r"\s*(OBSOLETE|NO LONGER IMPLEMENTED)", spec.get("info", ""), re.I):
        rep.add("WARN", f"&{nl}: {key} is marked obsolete in the {version} documentation")


# --------------------------------------------------------------------------
# pw.x consistency checks (conditions that stop pw.x at start-up)
# --------------------------------------------------------------------------
def check_pw(parsed, version, rep: qeio.Report):
    g = lambda nl, k, d=None: qeio.get(parsed, nl, k, d)  # noqa: E731
    calc = _clean(g("CONTROL", "calculation", "scf"))
    space_group = g("SYSTEM", "space_group")
    for req in ("ibrav", "nat", "ntyp", "ecutwfc"):
        if req == "ibrav" and space_group is not None:
            continue
        if g("SYSTEM", req) is None:
            rep.add("FAIL", f"&SYSTEM: required keyword '{req}' missing")
    names = parsed["namelists"]
    if calc in ("relax", "md", "vc-relax", "vc-md") and "IONS" not in names:
        rep.add("FAIL", f"calculation='{calc}' needs an &IONS namelist (may be empty)")
    if calc in ("vc-relax", "vc-md") and "CELL" not in names:
        rep.add("FAIL", f"calculation='{calc}' needs a &CELL namelist (may be empty)")
    order = [n for n in parsed["namelist_order"] if n in
             ("CONTROL", "SYSTEM", "ELECTRONS", "IONS", "CELL", "FCP", "RISM")]
    canon = ["CONTROL", "SYSTEM", "ELECTRONS", "IONS", "CELL", "FCP", "RISM"]
    if order != sorted(order, key=canon.index):
        rep.add("FAIL", "namelists must appear in the order CONTROL, SYSTEM, ELECTRONS, "
                f"IONS, CELL, FCP, RISM (found {', '.join(order)})")
    nat, ntyp = g("SYSTEM", "nat"), g("SYSTEM", "ntyp")
    species = qeio.card(parsed, "ATOMIC_SPECIES")
    positions = qeio.card(parsed, "ATOMIC_POSITIONS")
    if species is None:
        rep.add("FAIL", "ATOMIC_SPECIES card missing")
    if positions is None:
        rep.add("FAIL", "ATOMIC_POSITIONS card missing")
    labels = []
    if species:
        labels = [ln.split()[0] for ln in species["lines"] if ln.split()]
        if isinstance(ntyp, int) and len(labels) != ntyp:
            rep.add("FAIL", f"ntyp = {ntyp} but ATOMIC_SPECIES lists {len(labels)} species")
        for ln in species["lines"]:
            parts = ln.split()
            if len(parts) < 3:
                rep.add("FAIL", f"ATOMIC_SPECIES line '{ln}' needs label, mass and UPF file")
    if positions:
        if not positions["option"]:
            rep.add("WARN", "ATOMIC_POSITIONS without units: QE assumes 'alat' (deprecated); "
                    "give (angstrom), (bohr), (crystal) or (alat) explicitly")
        rows = [ln.split() for ln in positions["lines"] if ln.split()]
        if isinstance(nat, int) and len(rows) != nat:
            rep.add("FAIL", f"nat = {nat} but ATOMIC_POSITIONS has {len(rows)} lines")
        for r in rows:
            if labels and r[0] not in labels:
                rep.add("FAIL", f"atom label '{r[0]}' not defined in ATOMIC_SPECIES")
            if len(r) not in (4, 7) and positions["option"] != "crystal_sg":
                rep.add("FAIL", f"ATOMIC_POSITIONS line '{' '.join(r)}' must have 4 or 7 "
                        "columns ('wrong number of columns')")
        _check_overlaps(rows, positions["option"], rep)
    ibrav = g("SYSTEM", "ibrav")
    cellp = qeio.card(parsed, "CELL_PARAMETERS")
    has_celldm = bool(qeio.values_by_base(parsed, "SYSTEM", "celldm"))
    has_a = g("SYSTEM", "a") is not None
    if ibrav == 0 and cellp is None:
        rep.add("FAIL", "ibrav = 0 needs a CELL_PARAMETERS card")
    if has_celldm and has_a:
        rep.add("FAIL", "give either celldm(i) or A, B, C, cosAB... - not both")
    if cellp is not None and ibrav not in (0, None):
        rep.add("WARN", f"CELL_PARAMETERS given with ibrav = {ibrav}; QE uses ibrav")
    if ibrav == 0 and cellp is not None and not cellp["option"]:
        rep.add("WARN", "CELL_PARAMETERS without units; give (angstrom), (bohr) or (alat)")
    if ibrav not in (0, None) and not has_celldm and not has_a and space_group is None:
        rep.add("FAIL", f"ibrav = {ibrav} needs celldm(1) or A")
    if qeio.card(parsed, "K_POINTS") is None:
        rep.add("WARN", "K_POINTS card missing: QE uses the Gamma point only (tpiba, 1 point)")
    kp = qeio.card(parsed, "K_POINTS")
    # spin
    nspin = g("SYSTEM", "nspin", 1)
    noncolin = g("SYSTEM", "noncolin", False)
    lspinorb = g("SYSTEM", "lspinorb", False)
    smag = qeio.values_by_base(parsed, "SYSTEM", "starting_magnetization")
    totmag = g("SYSTEM", "tot_magnetization")
    occ = _clean(g("SYSTEM", "occupations", "fixed"))
    if noncolin and nspin == 2:
        rep.add("FAIL", "noncolin = .true. and nspin = 2 are conflicting flags")
    if nspin not in (1, 2, 4):
        rep.add("FAIL", f"nspin = {nspin} is not allowed (1 or 2; noncollinear uses noncolin)")
    constrained = _clean(g("SYSTEM", "constrained_magnetization", "none")) != "none"
    lscf = calc in ("scf", "relax", "md", "vc-relax", "vc-md")
    if nspin == 2 and lscf and occ not in ("fixed", "from_input") and not constrained \
            and not g("CONTROL", "twochem", False) \
            and (totmag is None or (isinstance(totmag, (int, float)) and totmag <= -9999)) \
            and not any(abs(v) > 0 for v in smag.values() if isinstance(v, (int, float))):
        rep.add("FAIL", "nspin = 2 needs a non-zero starting_magnetization(i) or "
                "tot_magnetization ('some starting_magnetization MUST be set')")
    if lspinorb and not noncolin:
        rep.add("FAIL", "lspinorb = .true. requires noncolin = .true. "
                "('spin orbit requires a non collinear calculation')")
    if totmag is not None and nspin != 2:
        if not (version == "7.5" and isinstance(totmag, (int, float)) and totmag <= -9999):
            rep.add("FAIL", "tot_magnetization requires nspin = 2")
    if version == "6.8" and isinstance(totmag, (int, float)) and totmag < 0:
        rep.add("FAIL", "QE 6.8 accepts only positive tot_magnetization")
    if occ == "fixed" and nspin == 2 and totmag is None:
        rep.add("FAIL", "fixed occupations with nspin = 2 need an integer tot_magnetization "
                "('fixed occupations and lsda need tot_magnetization')")
    if occ == "fixed" and isinstance(totmag, float) and abs(totmag - round(totmag)) > 1e-8:
        rep.add("FAIL", "fixed occupations require an integer tot_magnetization")
    if occ == "smearing" and g("SYSTEM", "degauss") is None:
        rep.add("WARN", "occupations = 'smearing' without degauss: QE's default degauss is 0 "
                "and the run stops ('smearing requires a value for gaussian broadening')")
    if occ.startswith("tetrahedra") and kp is not None and kp["option"] != "automatic":
        rep.add("FAIL", "tetrahedra need an automatic k-point grid")
    if kp is not None and kp["option"] == "gamma" and noncolin:
        rep.add("FAIL", "K_POINTS gamma (gamma_only) and noncolin are not allowed together")
    # hybrids
    dft = _clean(g("SYSTEM", "input_dft", ""))
    if dft and any(dft.startswith(h) for h in HYBRIDS):
        if calc in ("nscf", "bands"):
            if version == "6.8":
                rep.add("FAIL", "QE 6.8 stops: 'hybrid XC not allowed in non-scf calculations' "
                        "(PW/src/setup.f90). Use Wannier interpolation for hybrid bands")
            else:
                rep.add("WARN", "hybrid nscf/bands: allowed since 7.0 (ACE read from the scf "
                        "save; QE test-suite pw_workflow_exx_nscf) but the user guide still "
                        "says it is not implemented. Validate against scf eigenvalues")
        if kp is not None and kp["option"] == "automatic":
            nq = [g("SYSTEM", f"nqx{i}") for i in (1, 2, 3)]
            if all(v is None for v in nq):
                rep.add("INFO", "hybrid: nqx1-3 not set, the Fock q-mesh defaults to the "
                        "k-mesh in recent versions; converge it for total energies")
        if _clean(g("SYSTEM", "exxdiv_treatment", "")) == "vcut_ws" and ibrav not in (1, 6, 8, None) \
                and ibrav != 0:
            rep.add("WARN", "exxdiv_treatment='vcut_ws' stops for non-orthogonal cells "
                    "(coulomb_vcut.f90: 'non-orthogonal axis untested')")
        if g("SYSTEM", "ecutfock") is not None:
            rep.add("INFO", "ecutfock < ecutrho works only with norm-conserving PPs and no "
                    "stress; pw.x ignores it for US/PAW")
    # vdW
    vdw = _clean(g("SYSTEM", "vdw_corr", ""))
    if vdw and g("SYSTEM", "london") and vdw not in ("grimme-d2", "dft-d"):
        rep.add("FAIL", "must choose a unique vdW correction (vdw_corr and london)")
    if version == "7.5" and vdw == "many-body dispersion":
        rep.add("FAIL", "vdw_corr = 'many-body dispersion' was renamed: use 'mbd' in 7.x")
    # slabs and fields
    tefield, dipfield = g("CONTROL", "tefield", False), g("CONTROL", "dipfield", False)
    if dipfield and not tefield:
        rep.add("FAIL", "dipfield = .true. requires tefield = .true.")
    if tefield and g("SYSTEM", "edir") is None:
        rep.add("FAIL", "tefield = .true. needs edir (and emaxpos, eopreg; eamp = 0 for a "
                "pure dipole correction)")
    if g("CONTROL", "gate", False) and tefield and not dipfield:
        rep.add("FAIL", "gate cannot be used with tefield if the dipole correction is not active")
    iso = _clean(g("SYSTEM", "assume_isolated", "none"))
    if iso in ("makov-payne", "m-p", "mp") and ibrav not in (1, 2, 3):
        rep.add("WARN", "Makov-Payne correction is defined only for cubic lattices")
    if iso == "2d" and tefield:
        rep.add("WARN", "assume_isolated='2D' together with tefield/dipfield: check that this "
                "is intended (both act on the electrostatics along z)")
    if g("SYSTEM", "tot_charge") not in (None, 0, 0.0) and iso in ("none",) and not tefield:
        rep.add("INFO", "charged periodic cell: energies converge slowly with vacuum; for "
                "slabs consider assume_isolated='2D' (or 'esm'), for molecules 'mt'")
    # restart and paths
    if _clean(g("CONTROL", "restart_mode", "from_scratch")) == "restart":
        rep.add("INFO", "restart_mode='restart' works only after a clean stop (max_seconds "
                "or prefix.EXIT) with the same number of processes and parallelisation")
    if calc in ("nscf", "bands") and g("SYSTEM", "nbnd") is None:
        rep.add("INFO", f"{calc}: set nbnd explicitly if you need empty bands")
    # DFT+U card per version
    hub = qeio.card(parsed, "HUBBARD")
    if hub is not None and version == "6.8":
        rep.add("FAIL", "HUBBARD card is QE >= 7.1 syntax; in 6.8 use lda_plus_u, "
                "Hubbard_U(i) and U_projection_type in &SYSTEM")
    if hub is not None and not hub["option"]:
        rep.add("FAIL", "HUBBARD card needs the projector type, e.g. HUBBARD (ortho-atomic)")
    return calc


def _check_overlaps(rows, unit, rep):
    """Flag atoms closer than 0.5 Angstrom (only for angstrom/bohr positions)."""
    unit = (unit or "").lower()
    if unit not in ("angstrom", "bohr"):
        return
    fac = 1.0 if unit == "angstrom" else 0.529177
    pts = []
    for r in rows:
        try:
            pts.append(tuple(float(x.replace("d", "e").replace("D", "e")) * fac for x in r[1:4]))
        except ValueError:
            return
    for i in range(len(pts)):
        for j in range(i + 1, len(pts)):
            d = sum((a - b) ** 2 for a, b in zip(pts[i], pts[j])) ** 0.5
            if d < 0.5:
                rep.add("FAIL", f"atoms {i + 1} and {j + 1} are {d:.3f} A apart "
                        "(periodic images not checked)")


def check_neb_images(engine, rep):
    """Every image of a neb.x input needs the same number of atoms (nat)."""
    imgs = [c for c in engine["cards"] if c["name"] == "ATOMIC_POSITIONS"]
    markers = engine.get("neb_markers", [])
    if "FIRST_IMAGE" not in markers or "LAST_IMAGE" not in markers:
        rep.add("FAIL", "neb.x engine input needs BEGIN_POSITIONS with FIRST_IMAGE and LAST_IMAGE")
    try:
        nat = int(str(qeio.get(engine, "SYSTEM", "nat")))
    except (TypeError, ValueError):
        return
    if len(imgs) < 2:
        rep.add("FAIL", f"neb.x needs at least two images, found {len(imgs)} ATOMIC_POSITIONS")
    for k, c in enumerate(imgs, 1):
        if len(c["lines"]) != nat:
            rep.add("FAIL", f"image {k}: {len(c['lines'])} atoms, but nat = {nat} "
                    "(same atoms, same order in every image)")


def check_ph(parsed, version, rep):
    if parsed.get("title") is None:
        rep.add("FAIL", "ph.x input needs a title line before &INPUTPH")
    ldisp = qeio.get(parsed, "INPUTPH", "ldisp", False)
    qplot = qeio.get(parsed, "INPUTPH", "qplot", False)
    if ldisp and not qplot and any(qeio.get(parsed, "INPUTPH", f"nq{i}") is None for i in (1, 2, 3)):
        rep.add("FAIL", "ldisp = .true. needs nq1, nq2, nq3")
    if not ldisp and not qeio.get(parsed, "INPUTPH", "qplot", False) and not parsed.get("trailing"):
        rep.add("WARN", "ph.x without ldisp: give the q-point (xq) line after the namelist "
                "(Gamma: 0.0 0.0 0.0)")
    if qeio.get(parsed, "INPUTPH", "lraman", False):
        rep.add("INFO", "lraman needs norm-conserving PPs, an insulator and no noncolin "
                "(checked by ph.x)")


def check_parallel_defaults(parsed, exe, rep):
    outdir = None
    for nl in parsed["namelists"].values():
        if "outdir" in nl:
            outdir = nl["outdir"]["value"]
    if outdir is None and exe in ("pw", "ph", "pp", "projwfc", "dos", "bands", "hp",
                                  "pw2wannier90"):
        rep.add("INFO", "outdir not set: QE uses $ESPRESSO_TMPDIR or './'; all steps of a "
                "chain must use the same outdir and prefix")


PLACEHOLDER_RE = re.compile(r"\{[^{}\n]{1,120}\}")


# Card options that QE accepts in braces, e.g. "ATOMIC_POSITIONS {alat}".
CARD_OPTIONS = {"alat", "bohr", "angstrom", "crystal", "crystal_sg", "tpiba", "automatic",
                "gamma", "tpiba_b", "crystal_b", "tpiba_c", "crystal_c", "atomic",
                "ortho-atomic", "norm-atomic", "wf", "pseudo"}


def find_placeholders(text: str) -> list[str]:
    """Template placeholders such as {NAT} or {4 lines: ...}, outside '!' comments.

    Brace pairs holding a QE card option ({alat}, {crystal}, ...) are valid input, not
    placeholders."""
    found = []
    for line in text.splitlines():
        code = line.split("!", 1)[0]
        for m in PLACEHOLDER_RE.finditer(code):
            inner = m.group(0)[1:-1].strip().lower()
            if inner in CARD_OPTIONS:
                continue
            if m.group(0) not in found:
                found.append(m.group(0))
    return found


def run(path, exe=None, version=None, qe_output=None, pseudo_dir=None,
        allow_placeholders=False):
    text = Path(path).read_text(errors="replace")
    rep = qeio.Report()
    placeholders = find_placeholders(text)
    if placeholders and allow_placeholders:
        rep.add("INFO", f"{len(placeholders)} template placeholder(s) left unfilled "
                "(--allow-placeholders)")
    elif placeholders:
        shown = ", ".join(placeholders[:8]) + (", and more" if len(placeholders) > 8 else "")
        rep.add("FAIL", f"unfilled template placeholders: {shown}. Fill them in, then rerun "
                "the check (other checks are skipped until then)")
        return rep, exe, qeio.nearest_supported(version)
    parsed = qeio.parse_qe_input(text)
    for p in parsed["problems"]:
        rep.add("FAIL" if "not closed" in p else "WARN", p)
    if qe_output and not version:
        v = qeio.detect_version(Path(qe_output).read_text(errors="replace")[:5000])
        if v:
            rep.add("INFO", f"QE version from output header: {v}")
        version = v
    table_version = qeio.nearest_supported(version)
    if version and version not in qeio.SUPPORTED_VERSIONS:
        rep.add("INFO", f"QE {version}: using the {table_version} keyword tables")
    exe = exe or qeio.detect_executable(parsed)
    if exe is None:
        rep.add("WARN", "could not tell which QE program this input is for (or it is not one "
                "of the programs in scope); use --exe")
        return rep, None, table_version
    rep.add("INFO", f"checking as {exe}.x against QE {table_version} keyword tables")
    if exe == "neb":
        check_keywords(parsed, "neb", table_version, rep)
        if parsed.get("engine"):
            check_keywords(parsed["engine"], "pw", table_version, rep)
            check_pw(parsed["engine"], table_version, rep)
            check_neb_images(parsed["engine"], rep)
    else:
        check_keywords(parsed, exe, table_version, rep)
    if exe == "pw":
        check_pw(parsed, table_version, rep)
    if exe == "ph":
        check_ph(parsed, table_version, rep)
    check_parallel_defaults(parsed, exe, rep)
    if pseudo_dir and exe in ("pw", "neb"):
        try:
            import pp_info
            target = parsed["engine"] if exe == "neb" and parsed.get("engine") else parsed
            pp_info.check_input_against_pps(target, pseudo_dir, rep)
        except Exception as exc:  # keep the core check usable without PPs
            rep.add("WARN", f"pseudopotential checks skipped: {exc}")
    if allow_placeholders and placeholders:
        # Messages caused by an unfilled placeholder say nothing about the template itself.
        keys = [ph[1:-1].split()[0].strip(";,:") for ph in placeholders if ph[1:-1].split()]
        rep.items = [(l, m) for l, m in rep.items
                     if l not in ("FAIL", "WARN") or not any("{" + k in m for k in keys)]
        rep.items = [(l, m) for l, m in rep.items
                     if not (l == "FAIL" and m.startswith(("nat = ", "ntyp = ")))]
    if not any(l in ("FAIL", "WARN") for l, _ in rep.items):
        rep.add("PASS", "no problems found")
    return rep, exe, table_version


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Pre-flight check of a QE input file.")
    ap.add_argument("input")
    ap.add_argument("--exe", choices=qeio.EXECUTABLES, help="program (auto-detected)")
    ap.add_argument("--version", help="QE version, e.g. 6.8 or 7.5 (default 7.5)")
    ap.add_argument("--qe-output", help="an output of the same QE build, to read its version")
    ap.add_argument("--pseudo-dir", help="also check the UPF files named in ATOMIC_SPECIES")
    ap.add_argument("--allow-placeholders", action="store_true",
                    help="check a template: report {PLACEHOLDERS} as INFO and go on")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    if not Path(a.input).is_file():
        print(f"FAIL input file not found: {a.input}\nRESULT FAIL")
        return 1
    rep, exe, ver = run(a.input, a.exe, a.version, a.qe_output, a.pseudo_dir,
                        a.allow_placeholders)
    if a.json:
        d = rep.as_dict()
        d.update({"executable": exe, "version_table": ver})
        print(json.dumps(d, indent=1))
    else:
        print(rep.text())
        print(f"RESULT {rep.worst()}")
    return rep.exit_code()


if __name__ == "__main__":
    raise SystemExit(main())
