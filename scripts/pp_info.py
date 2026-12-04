#!/usr/bin/env python3
"""Read pseudopotential (UPF v1 and v2) headers and check them against an input.

Reports element, pseudopotential type (NC/US/PAW), relativistic treatment
(scalar / full, has_so), functional, Z_valence, whether pseudo-atomic
wavefunctions are present (needed by projwfc.x, Hubbard projectors,
pw2wannier90 atom_proj), non-linear core correction, suggested cutoffs written
by the generator, and the MD5 checksum of the file.

Usage
-----
    python pp_info.py Si.pbe-n-rrkjus_psl.1.0.0.UPF
    python pp_info.py ~/pseudo/*.UPF --json
    python pp_info.py --cutoffs ~/pseudo/cutoffs.json ~/pseudo/B*.upf     # SSSP-style cutoffs + md5
    python pp_info.py --check pw.in --pseudo-dir ~/pseudo                   # input vs PPs

Standard library only. Never downloads anything.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import qeio  # noqa: E402


def _attr(text: str, name: str):
    m = re.search(rf'\b{name}\s*=\s*"([^"]*)"', text, re.I)
    return m.group(1).strip() if m else None


def _bool(v):
    if v is None:
        return None
    return v.strip().upper().startswith("T") or v.strip().lower() == ".true."


def read_upf(path: str | Path) -> dict:
    p = Path(path)
    raw = p.read_bytes()
    text = raw.decode("latin-1", errors="replace")
    info: dict = {"file": p.name, "path": str(p), "md5": hashlib.md5(raw).hexdigest()}
    m = re.search(r"<PP_HEADER(.*?)/?>", text, re.S)
    if m and "=" in m.group(1):          # UPF v2 (attributes)
        h = m.group(1)
        info["upf_version"] = _attr(text[:500], "version") or "2"
        info["element"] = (_attr(h, "element") or "").strip()
        info["pseudo_type"] = (_attr(h, "pseudo_type") or "").upper()
        info["relativistic"] = (_attr(h, "relativistic") or "").lower()
        info["is_ultrasoft"] = _bool(_attr(h, "is_ultrasoft"))
        info["is_paw"] = _bool(_attr(h, "is_paw"))
        info["has_so"] = _bool(_attr(h, "has_so"))
        # NB: UPF v2 has_wfc means all-electron/PAW wavefunctions (PP_FULL_WFC),
        # not the pseudo-atomic PP_CHI used by projwfc.x; see has_atomic_wfc.
        info["has_full_wfc"] = _bool(_attr(h, "has_wfc"))
        info["core_correction"] = _bool(_attr(h, "core_correction"))
        info["functional"] = re.sub(r"\s+", " ", _attr(h, "functional") or "").strip()
        zv = _attr(h, "z_valence")
        info["z_valence"] = float(zv.replace("D", "E")) if zv else None
        nw = _attr(h, "number_of_wfc")
        info["number_of_wfc"] = int(nw) if nw and nw.strip().lstrip("-").isdigit() else None
        info["l_max"] = int(_attr(h, "l_max") or -1)
        info["generated"] = _attr(h, "generated")
    elif "<PP_HEADER>" in text:           # UPF v1 (positional lines)
        info["upf_version"] = "1"
        block = text.split("<PP_HEADER>", 1)[1].split("</PP_HEADER>", 1)[0]
        lines = [ln.split() for ln in block.strip().splitlines()]
        try:
            info["element"] = lines[1][0]
            info["pseudo_type"] = lines[2][0].upper()
            info["core_correction"] = _bool(lines[3][0])
            info["functional"] = " ".join(x for x in lines[4][:4]
                                         if not x.lower().startswith("exchange"))
            info["z_valence"] = float(lines[5][0].replace("D", "E"))
            for ln in block.splitlines():
                if "Number of Wavefunctions" in ln:
                    info["number_of_wfc"] = int(ln.split()[0])
                if "Suggested cutoff for wfc and rho" in ln:
                    a, b = (float(x.replace("D", "E")) for x in ln.split()[:2])
                    if a > 0:
                        info["suggested_ecutwfc_ry"] = a
                    if b > 0:
                        info["suggested_ecutrho_ry"] = b
        except (IndexError, ValueError):
            info["parse_warning"] = "could not read the UPF v1 header completely"
        info["is_ultrasoft"] = info.get("pseudo_type") in ("US", "USPP", "PAW")
        info["is_paw"] = info.get("pseudo_type") == "PAW"
        info["has_so"] = "<PP_ADDINFO>" in text
        info["relativistic"] = "full" if info["has_so"] else "scalar?"
    else:
        info["parse_warning"] = "no PP_HEADER found: not a UPF file?"
        return info
    pt = info.get("pseudo_type", "")
    if pt in ("SL", "NC") and not info.get("is_ultrasoft"):
        info["kind"] = "NC"
    elif info.get("is_paw") or pt == "PAW":
        info["kind"] = "PAW"
    elif info.get("is_ultrasoft") or pt in ("US", "USPP"):
        info["kind"] = "US"
    else:
        info["kind"] = pt or "?"
    if info.get("has_so") or info.get("relativistic") == "full":
        info["fully_relativistic"] = True
    else:
        info["fully_relativistic"] = False
    w = re.search(r"Suggested minimum cutoff for wavefunctions:\s*([\d.]+)\s*Ry", text)
    r = re.search(r"Suggested minimum cutoff for charge density:\s*([\d.]+)\s*Ry", text)
    if w:
        info["suggested_ecutwfc_ry"] = float(w.group(1))
    if r:
        info["suggested_ecutrho_ry"] = float(r.group(1))
    n_chi = len(re.findall(r"<PP_CHI[\s.>]", text))
    if info.get("number_of_wfc") is not None:
        info["has_atomic_wfc"] = info["number_of_wfc"] > 0
    else:
        info["has_atomic_wfc"] = n_chi > 0
    return info


def load_cutoffs(path: str | Path) -> dict:
    """Read SSSP-style cutoffs JSON: {El: {cutoff_wfc, cutoff_rho[, filename, md5]}}."""
    data = json.loads(Path(path).read_text())
    out = {}
    for el, v in data.items():
        if not isinstance(v, dict):
            continue
        wfc = v.get("cutoff_wfc", v.get("ecutwfc"))
        rho = v.get("cutoff_rho", v.get("ecutrho"))
        if rho is None and wfc is not None and v.get("dual"):
            rho = wfc * v["dual"]
        out[el] = {"ecutwfc": wfc, "ecutrho": rho, "filename": v.get("filename"),
                   "md5": v.get("md5"), "source": v.get("pseudopotential")}
    return out


def functional_family(f: str | None) -> str:
    """Rough family of a UPF functional string: pbe, pbesol, lda, pw91, blyp, ..."""
    s = (f or "").upper().replace("-", " ")
    toks = s.split()
    if not toks:
        return "?"
    if "PBESOL" in s or "PSX" in toks or "PSC" in toks:
        return "pbesol"
    if "PBE" in toks or ("PBX" in toks and "PBC" in toks) or s.strip() in ("GGA PBE",):
        return "pbe"
    if "BLYP" in s or ("B88" in toks and "BLYP" in toks) or ("LYP" in toks):
        return "blyp"
    if "PW91" in s or ("GGX" in toks and "GGC" in toks):
        return "pw91"
    if s.strip() in ("PZ", "LDA", "SLA PZ", "SLA PW") or (len(toks) >= 2 and toks[1] in ("PZ", "PW")
                                                          and (len(toks) < 3 or toks[2] in ("NOGX", "NOGC"))):
        return "lda"
    return s.lower()


def check_input_against_pps(parsed: dict, pseudo_dir: str, rep: qeio.Report) -> None:
    species = qeio.card(parsed, "ATOMIC_SPECIES")
    if species is None:
        return
    pdir = Path(pseudo_dir).expanduser()
    infos = {}
    for ln in species["lines"]:
        parts = ln.split()
        if len(parts) < 3:
            continue
        label, fname = parts[0], parts[2]
        f = pdir / fname
        if not f.exists():
            rep.add("FAIL", f"pseudopotential '{fname}' for {label} not found in {pdir} "
                    "(pw.x: readpp 'file ... not found')")
            continue
        infos[label] = read_upf(f)
    if not infos:
        return
    g = lambda nl, k, d=None: qeio.get(parsed, nl, k, d)  # noqa: E731
    fams = {functional_family(i.get("functional")) for i in infos.values()}
    dft = str(g("SYSTEM", "input_dft", "") or "").lower()
    if len(fams) > 1 and not dft:
        rep.add("FAIL", f"pseudopotentials were generated with different functionals {sorted(fams)} "
                "and input_dft is not set ('inconsistent DFT read from PP files')")
    elif dft:
        base = {"hse": "pbe", "pbe0": "pbe", "b3lyp": "blyp", "pbe": "pbe", "pbesol": "pbesol",
                "pz": "lda", "lda": "lda", "blyp": "blyp"}.get(dft.split("-")[0], None)
        if base and fams - {base}:
            rep.add("WARN", f"input_dft = '{dft}' overrides PPs generated with {sorted(fams)}: "
                    f"QE recommends {base.upper()} pseudopotentials for this functional")
    kinds = {i.get("kind") for i in infos.values()}
    ecutwfc, ecutrho = g("SYSTEM", "ecutwfc"), g("SYSTEM", "ecutrho")
    if isinstance(ecutwfc, (int, float)):
        rho = ecutrho if isinstance(ecutrho, (int, float)) else 4 * ecutwfc
        if kinds & {"US", "PAW"} and rho < 8 * ecutwfc - 1e-6:
            rep.add("WARN", f"US/PAW potentials with ecutrho = {rho:g} Ry < 8 x ecutwfc: usually "
                    "too low (check the PP recommendations or converge it)")
        for lab, i in infos.items():
            sw = i.get("suggested_ecutwfc_ry")
            if sw and ecutwfc < sw:
                rep.add("WARN", f"{lab}: ecutwfc {ecutwfc} Ry below the generator's suggestion "
                        f"{sw} Ry ({i['file']})")
            sr = i.get("suggested_ecutrho_ry")
            if sr and rho < sr:
                rep.add("WARN", f"{lab}: ecutrho {rho:g} Ry below the suggestion {sr} Ry")
    if g("SYSTEM", "lspinorb", False):
        nonrel = [l for l, i in infos.items() if not i.get("fully_relativistic")]
        if len(nonrel) == len(infos):
            rep.add("FAIL", "lspinorb = .true. but no fully relativistic PP "
                    "('Spin-orbit calculations require at least one spin-orbit pseudo')")
        elif nonrel:
            rep.add("WARN", f"lspinorb with scalar-relativistic PPs for {nonrel}: SOC is "
                    "neglected on those species")
    elif any(i.get("fully_relativistic") for i in infos.values()):
        rep.add("INFO", "fully relativistic PPs without lspinorb: pw.x averages them to scalar")
    is_hybrid = any(dft.startswith(h) for h in ("hse", "pbe0", "b3lyp", "gau", "x3lyp"))
    calc = str(g("CONTROL", "calculation", "scf")).lower()
    if is_hybrid and kinds & {"US", "PAW"}:
        if calc in ("relax", "vc-relax", "md", "vc-md"):
            rep.add("FAIL", "hybrid functional with US/PAW potentials: forces are not "
                    "implemented ('forces for hybrid functionals + US/PAW not implemented')")
        if g("SYSTEM", "ecutfock") is not None:
            rep.add("WARN", "ecutfock is ignored with US/PAW potentials")
        if g("SYSTEM", "noncolin", False):
            rep.add("FAIL", "noncollinear hybrid with USPP is not implemented")
    no_wfc = [l for l, i in infos.items() if i.get("has_atomic_wfc") is False]
    if no_wfc:
        rep.add("INFO", f"no pseudo-atomic wavefunctions in the PPs of {no_wfc} (e.g. original "
                "SG15): projwfc.x, Hubbard projectors and pw2wannier90 atom_proj will not "
                "work; starting wavefunctions fall back to random")
    if qeio.card(parsed, "HUBBARD") is not None and no_wfc:
        rep.add("FAIL", f"HUBBARD card needs atomic wavefunctions in the PPs of {no_wfc}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Read UPF headers; check PPs against an input.")
    ap.add_argument("files", nargs="*", help="UPF files")
    ap.add_argument("--cutoffs", help="SSSP-style cutoffs.json to compare and verify md5")
    ap.add_argument("--check", help="a pw.x (or neb.x) input to check against its PPs")
    ap.add_argument("--pseudo-dir", help="directory with the UPF files (for --check)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    code = 0
    if a.check:
        parsed = qeio.parse_qe_input(Path(a.check).read_text(errors="replace"))
        if parsed.get("engine"):
            parsed = parsed["engine"]
        pdir = a.pseudo_dir or qeio.get(parsed, "CONTROL", "pseudo_dir")
        if not pdir:
            print("FAIL no --pseudo-dir and no pseudo_dir in the input")
            return 1
        rep = qeio.Report()
        check_input_against_pps(parsed, pdir, rep)
        if not rep.items:
            rep.add("PASS", "pseudopotentials consistent with the input")
        print(json.dumps(rep.as_dict(), indent=1) if a.json else rep.text())
        code = rep.exit_code()
    cut = load_cutoffs(a.cutoffs) if a.cutoffs else {}
    infos = []
    for f in a.files:
        i = read_upf(f)
        c = cut.get(i.get("element", ""))
        if c:
            i["library_cutoffs_ry"] = {"ecutwfc": c["ecutwfc"], "ecutrho": c["ecutrho"]}
            if c.get("md5"):
                i["md5_matches_library"] = (c["md5"].lower() == i["md5"])
                if not i["md5_matches_library"] and c.get("filename") == i["file"]:
                    code = 1
        infos.append(i)
    if infos:
        if a.json:
            print(json.dumps(infos if len(infos) > 1 else infos[0], indent=1))
        else:
            for i in infos:
                fr = "FR" if i.get("fully_relativistic") else "SR"
                wfc = {True: "yes", False: "NO", None: "?"}[i.get("has_atomic_wfc")]
                line = (f"{i.get('element', '?'):3s} {i.get('kind', '?'):3s} {fr} "
                        f"Zval={i.get('z_valence')} xc='{i.get('functional')}' "
                        f"nlcc={i.get('core_correction')} atomic_wfc={wfc} md5={i['md5']}  {i['file']}")
                if i.get("suggested_ecutwfc_ry"):
                    line += f"  suggested {i['suggested_ecutwfc_ry']}/{i.get('suggested_ecutrho_ry')} Ry"
                if i.get("library_cutoffs_ry"):
                    lc = i["library_cutoffs_ry"]
                    line += f"  library {lc['ecutwfc']}/{lc['ecutrho']} Ry"
                if i.get("md5_matches_library") is False:
                    line += "  MD5 MISMATCH"
                if i.get("parse_warning"):
                    line += f"  ({i['parse_warning']})"
                print(line)
            if cut and infos:
                els = [i.get("element") for i in infos if i.get("element") in cut]
                if els:
                    w = max(cut[e]["ecutwfc"] or 0 for e in els)
                    r = max(cut[e]["ecutrho"] or 0 for e in els)
                    print(f"INFO library recommendation for {sorted(set(els))}: "
                          f"ecutwfc = {w} Ry, ecutrho = {r} Ry (maximum over elements)")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
