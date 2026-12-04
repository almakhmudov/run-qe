#!/usr/bin/env python3
"""Parse and check Quantum ESPRESSO output files (QE 6.x and 7.x).

pw.x: program/version, parallel set-up, final and per-step total energies,
SCF convergence (iterations, accuracy history, NOT-converged runs), Fermi
energy or HOMO/LUMO, magnetisation, forces, stress, relaxation status
(bfgs converged / failed / step limit), EXX outer-loop information, timings,
warnings and the QE error block.
ph.x: frequencies per q-point and convergence. Other programs: JOB DONE,
errors and warnings.

Usage
-----
    python parse_output.py scf.out              # human summary with PASS/WARN/FAIL
    python parse_output.py relax.out --json     # machine-readable
    python parse_output.py *.out --brief        # one line per file

Exit status 1 if any file has FAIL (error block, missing JOB DONE, SCF not
converged, relaxation failed). Standard library only.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import qeio  # noqa: E402

RY_TO_EV = 13.605693122994
F_NUM = r"[-+]?\d*\.?\d+(?:[EeDd][-+]?\d+)?"


def _f(x: str) -> float:
    return float(x.replace("D", "E").replace("d", "e"))


def parse_header(text: str) -> dict:
    out = {}
    m = re.search(r"Program\s+(\S+)\s+v\.?(\S+?)\s[^\n]*?starts on\s+(\S+)\s+at\s+(.+)", text)
    if m:
        out.update(program=m.group(1), version=m.group(2), date=m.group(3),
                   time=m.group(4).strip())
    m = re.search(r"Number of MPI processes:\s+(\d+)", text)
    if m:
        out["mpi_processes"] = int(m.group(1))
    m = re.search(r"Threads/MPI process:\s+(\d+)", text)
    if m:
        out["threads_per_process"] = int(m.group(1))
    m = re.search(r"running on\s+(\d+)\s+processor", text)
    if m and "mpi_processes" not in out:
        out["mpi_processes"] = int(m.group(1))
    if re.search(r"^\s*Serial version", text, re.M):
        out["serial"] = True
    m = re.search(r"K-points division:\s+npool\s*=\s*(\d+)", text)
    if m:
        out["npool"] = int(m.group(1))
    m = re.search(r"R & G space division:\s+proc/nbgrp/npool/nimage\s*=\s*(\d+)", text)
    if m:
        out["procs_per_pool"] = int(m.group(1))
    m = re.search(r"subspace diagonalization in iterative solution of the eigenvalue "
                  r"problem:\s*\n\s*(.+)", text)
    if m:
        out["diagonalization"] = m.group(1).strip()
    return out


def parse_error_block(text: str) -> dict | None:
    m = re.search(r"%{20,}\s*\n\s*Error in routine\s+(\S+)\s*\(\s*(-?\d+)\s*\):\s*\n(.*?)\n\s*%{20,}",
                  text, re.S)
    if not m:
        return None
    return {"routine": m.group(1), "code": int(m.group(2)),
            "message": " ".join(x.strip() for x in m.group(3).splitlines()).strip()}


def parse_warnings(text: str) -> list[str]:
    found = []
    for m in re.finditer(r"Message from routine\s+(\S+):\s*\n\s*(.+)", text):
        found.append(f"{m.group(1)}: {m.group(2).strip()}")
    for m in re.finditer(r"^\s*(?:WARNING|Warning)[:!]?\s*(.+)$", text, re.M):
        found.append(m.group(1).strip())
    neg = [max(_f(x), _f(y)) for x, y in re.findall(
        r"negative rho \(up, ?down\):\s+(" + F_NUM + r")\s+(" + F_NUM + ")", text)]
    if neg:
        found.append(f"negative rho in {len(neg)} SCF steps, largest {max(neg):.2e} "
                     "(ignore unless of order 0.1; raise ecutrho if large)")
    for pat in (r"(\d+) eigenvectors? not converged", r"c_bands:\s+(\d+) eigenvalues not converged",
                r"EXX: WARNING: q-point mesh has been updated!",
                r"Threshold \(ethr\) on eigenvalues was too large"):
        for m in re.finditer(pat, text):
            found.append(m.group(0).strip())
    # collapse repeats
    out, seen = [], {}
    for w in found:
        seen[w] = seen.get(w, 0) + 1
    for w, n in seen.items():
        out.append(w if n == 1 else f"{w}  (x{n})")
    return out


def parse_pw(text: str) -> dict:
    d: dict = {}
    m = re.search(r"number of atoms/cell\s*=\s*(\d+)", text)
    nat = int(m.group(1)) if m else None
    d["nat"] = nat
    for key, pat in (("nelec", r"number of electrons\s*=\s*(" + F_NUM + ")"),
                     ("nbnd", r"number of Kohn-Sham states\s*=\s*(\d+)"),
                     ("ecutwfc_ry", r"kinetic-energy cutoff\s*=\s*(" + F_NUM + ")"),
                     ("ecutrho_ry", r"charge density cutoff\s*=\s*(" + F_NUM + ")"),
                     ("conv_thr", r"convergence threshold\s*=\s*(" + F_NUM + ")"),
                     ("mixing_beta", r"mixing beta\s*=\s*(" + F_NUM + ")"),
                     ("nks", r"number of k points\s*=\s*(\d+)")):
        mm = re.search(pat, text)
        if mm:
            d[key] = _f(mm.group(1)) if "." in mm.group(1) or "E" in mm.group(1).upper() else int(mm.group(1))
    mm = re.search(r"Exchange-correlation\s*=\s*(.+)", text)
    if mm:
        d["xc"] = mm.group(1).strip()
    mm = re.search(r"FFT dimensions: \(\s*(\d+),\s*(\d+),\s*(\d+)\)", text)
    if mm:
        d["fft_dense"] = [int(mm.group(i)) for i in (1, 2, 3)]
    mm = re.search(r"Estimated (?:max dynamical|total) RAM per process\s*>\s*(" + F_NUM + r")\s*(\w+)", text)
    if mm:
        d["ram_per_process"] = f"{mm.group(1)} {mm.group(2)}"
    mm = re.search(r"Estimated total dynamical RAM\s*>\s*(" + F_NUM + r")\s*(\w+)", text)
    if mm:
        d["ram_total"] = f"{mm.group(1)} {mm.group(2)}"
    mm = re.search(r"EXX: q-point mesh:\s+(\d+)\s+(\d+)\s+(\d+)", text)
    if mm:
        d["exx_q_mesh"] = [int(mm.group(i)) for i in (1, 2, 3)]
    if "EXX-fraction" in text:
        mm = re.search(r"EXX-fraction\s*=\s*(" + F_NUM + ")", text)
        d["exx_fraction"] = _f(mm.group(1)) if mm else None
        d["dexx"] = [_f(x) for x in re.findall(r"est\. exchange err \(dexx\)\s*=\s*(" + F_NUM + ")", text)]
    mm = re.search(r"Sym\. Ops\.|No symmetry found", text)
    sym = re.search(r"(\d+)\s+Sym\. Ops\.", text)
    if sym:
        d["nsym"] = int(sym.group(1))
    elif mm:
        d["nsym"] = 1

    # SCF iterations: accuracy history per ionic step
    steps = re.split(r"\n\s*(?=Self-consistent Calculation)", text)
    scf_blocks = [b for b in steps if "Self-consistent Calculation" in b]
    acc_hist = []
    for b in scf_blocks:
        acc = [_f(x) for x in re.findall(r"estimated scf accuracy\s*<\s*(" + F_NUM + ")", b)]
        acc_hist.append(acc)
    d["scf_accuracy_history"] = acc_hist
    d["scf_cycles"] = len(scf_blocks)
    d["scf_iterations"] = [int(x) for x in re.findall(
        r"convergence has been achieved in\s+(\d+)\s+iterations", text)]
    d["scf_not_converged"] = len(re.findall(r"convergence NOT achieved", text))
    energies = [_f(x) for x in re.findall(r"^!\s+total energy\s*=\s*(" + F_NUM + r")\s*Ry", text, re.M)]
    d["energies_ry"] = energies
    if energies:
        d["final_energy_ry"] = energies[-1]
        d["final_energy_ev"] = energies[-1] * RY_TO_EV
    fe = re.findall(r"Final (energy|enthalpy)\s*=\s*(" + F_NUM + r")\s*Ry", text)
    if fe:
        d["final_" + fe[-1][0] + "_ry"] = _f(fe[-1][1])
    mm = re.findall(r"smearing contrib\. \(-TS\)\s*=\s*(" + F_NUM + ")", text)
    if mm:
        d["smearing_contrib_ry"] = _f(mm[-1])
    mm = re.findall(r"the Fermi energy is\s+(" + F_NUM + ")", text)
    if mm:
        d["fermi_energy_ev"] = _f(mm[-1])
    mm = re.findall(r"the spin up/dw Fermi energies are\s+(" + F_NUM + r")\s+(" + F_NUM + ")", text)
    if mm:
        d["fermi_energies_up_dw_ev"] = [_f(mm[-1][0]), _f(mm[-1][1])]
    mm = re.findall(r"highest occupied, lowest unoccupied level \(ev\):\s+(" + F_NUM + r")\s+(" + F_NUM + ")", text)
    if mm:
        d["homo_ev"], d["lumo_ev"] = _f(mm[-1][0]), _f(mm[-1][1])
        d["gap_ev"] = d["lumo_ev"] - d["homo_ev"]
    else:
        mm = re.findall(r"highest occupied level \(ev\):\s+(" + F_NUM + ")", text)
        if mm:
            d["homo_ev"] = _f(mm[-1])
    mm = re.findall(r"total magnetization\s*=\s*(" + F_NUM + r"(?:\s+" + F_NUM + r"){0,2})\s*Bohr", text)
    if mm:
        d["total_magnetization"] = [_f(x) for x in mm[-1].split()]
    mm = re.findall(r"absolute magnetization\s*=\s*(" + F_NUM + ")", text)
    if mm:
        d["absolute_magnetization"] = _f(mm[-1])
    # forces
    fblocks = re.findall(r"Forces acting on atoms.*?\n\n(.*?)\n\n", text, re.S)
    if fblocks:
        last = fblocks[-1]
        f = [[_f(x) for x in m.groups()] for m in re.finditer(
            r"atom\s+\d+\s+type\s+\d+\s+force\s*=\s*(" + F_NUM + r")\s+(" + F_NUM + r")\s+(" + F_NUM + ")", last)]
        if f:
            d["forces_ry_bohr"] = f
            d["max_force_ry_bohr"] = max((x * x + y * y + z * z) ** 0.5 for x, y, z in f)
    tf = re.findall(r"Total force\s*=\s*(" + F_NUM + ")", text)
    if tf:
        d["total_force_ry_bohr"] = _f(tf[-1])
    st = re.findall(r"total\s+stress\s+\(Ry/bohr\*\*3\)\s+\(kbar\)\s+P\s*=\s*(" + F_NUM + r")\s*\n"
                    r"((?:.*\n){3})", text)
    if st:
        d["pressure_kbar"] = _f(st[-1][0])
        rows = [ln.split() for ln in st[-1][1].strip().splitlines()]
        try:
            d["stress_kbar"] = [[_f(x) for x in r[3:6]] for r in rows]
        except (ValueError, IndexError):
            pass
    # relaxation
    calc = None
    if "BFGS Geometry Optimization" in text or "bfgs converged" in text or "bfgs failed" in text:
        calc = "relax"
    if re.search(r"Molecular Dynamics Calculation|Entering Dynamics", text):
        calc = "md"
    d["ionic_kind"] = calc
    rel = {}
    if calc == "relax":
        mm = re.search(r"bfgs converged in\s+(\d+)\s+scf cycles and\s+(\d+)\s+bfgs steps", text)
        rel["converged"] = bool(mm)
        if mm:
            rel["scf_cycles"], rel["bfgs_steps"] = int(mm.group(1)), int(mm.group(2))
        mm = re.search(r"bfgs failed after\s+(\d+)\s+scf cycles and\s+(\d+)\s+bfgs steps", text)
        if mm:
            rel["failed"] = True
            rel["converged"] = False
        rel["max_steps_reached"] = "The maximum number of steps has been reached" in text
        rel["history_reset"] = len(re.findall(r"history already reset", text))
        rel["final_coordinates"] = "Begin final coordinates" in text
        mm = re.search(r"\(criteria: energy <\s*(" + F_NUM + r") Ry, force <\s*(" + F_NUM + ")", text)
        if mm:
            rel["criteria"] = {"energy_ry": _f(mm.group(1)), "force_ry_bohr": _f(mm.group(2))}
        d["relaxation"] = rel
    # timing
    mm = re.findall(r"PWSCF\s*:\s*(.+?)CPU\s+(.+?)WALL", text)
    if mm:
        d["cpu_time"], d["wall_time"] = mm[-1][0].strip(), mm[-1][1].strip()
    mm = re.findall(r"total cpu time spent up to now is\s+(" + F_NUM + ")", text)
    if mm:
        d["last_cpu_time_s"] = _f(mm[-1])
    d["max_seconds_stop"] = bool(re.search(r"Maximum CPU time exceeded|max_seconds", text)
                                 and "stopping" in text.lower()
                                 and "JOB DONE" not in text)
    return d


def parse_ph(text: str) -> dict:
    d: dict = {"q_points": []}
    freq_re = re.compile(r"freq \(\s*\d+\)\s*=\s*(" + F_NUM + r")\s*\[THz\]\s*=\s*("
                         + F_NUM + r")\s*\[cm-1\]")
    parts = re.split(r"Diagonalizing the dynamical matrix", text)[1:]
    for part in parts:
        mq = re.search(r"q = \(\s*(" + F_NUM + r")\s+(" + F_NUM + r")\s+(" + F_NUM + r")\s*\)", part)
        block = part.split("Mode symmetry")[0]
        block = re.split(r"\n\s*\*{20,}\s*\n\s*\n", block + "\n\n", maxsplit=1)[0]
        cm = [_f(m.group(2)) for m in freq_re.finditer(block)]
        d["q_points"].append({"q": [_f(mq.group(i)) for i in (1, 2, 3)] if mq else None,
                              "freq_cm1": cm})
    d["converged_irreps"] = len(re.findall(r"Convergence has been achieved", text))
    d["not_converged"] = len(re.findall(r"No convergence has been achieved", text))
    d["negative_frequencies_cm1"] = [f for q in d["q_points"] for f in q["freq_cm1"] if f < -1e-6]
    d["dielectric"] = "Dielectric constant in cartesian axis" in text
    return d


def analyse(path: str) -> tuple[dict, qeio.Report]:
    text = Path(path).read_text(errors="replace")
    rep = qeio.Report()
    res = {"file": str(path)}
    hdr = parse_header(text)
    res.update(hdr)
    prog = (hdr.get("program") or "").upper()
    err = parse_error_block(text)
    if err:
        res["error"] = err
        rep.add("FAIL", f"QE error in routine {err['routine']} ({err['code']}): {err['message']}")
        hint = error_hint(err["message"])
        if hint:
            rep.add("INFO", f"see references/errors.md: {hint}")
    done = "JOB DONE" in text
    res["job_done"] = done
    if not done and not err and not hdr.get("program"):
        rep.add("INFO", "no QE program header (matdyn.x/q2r.x/lambda.x style output or a "
                "post-processing step): JOB DONE check skipped")
    elif not done and not err:
        rep.add("FAIL", "no 'JOB DONE': the run was killed (wall time, memory, node "
                "failure) or is still running; check the scheduler log and the CRASH file")
    if hdr.get("serial") is True:
        rep.add("INFO", "serial executable (check this was intended)")
    if prog in ("PWSCF", "NEB"):
        pw = parse_pw(text)
        res.update(pw)
        if pw["scf_not_converged"]:
            rep.add("FAIL", f"SCF NOT converged ({pw['scf_not_converged']} time(s)); results "
                    "of this run and of every later step that reads it are not valid")
        hist = [h for h in pw["scf_accuracy_history"] if h]
        if hist and pw["scf_not_converged"]:
            last = hist[-1][-6:]
            if len(last) >= 4 and max(last) / max(min(last), 1e-30) < 10:
                rep.add("INFO", "SCF accuracy stagnates/oscillates: lower mixing_beta, try "
                        "mixing_mode='local-TF' (slabs), more nbnd plus smearing for metals")
        if pw.get("final_energy_ry") is not None:
            rep.add("PASS", f"final total energy {pw['final_energy_ry']:.8f} Ry "
                    f"({pw['final_energy_ev']:.6f} eV)")
        if pw.get("smearing_contrib_ry") not in (None, 0.0) and abs(pw["smearing_contrib_ry"]) > 1e-4:
            rep.add("WARN", f"smearing contribution -TS = {pw['smearing_contrib_ry']:.6f} Ry: "
                    "check that it is small compared with the energy differences you need")
        rel = pw.get("relaxation")
        if rel:
            if rel.get("converged"):
                rep.add("PASS", f"relaxation converged ({rel.get('bfgs_steps')} bfgs steps)")
            elif rel.get("failed"):
                rep.add("FAIL", "bfgs failed (trust radius reset twice): restart from the last "
                        "geometry, check forces/thresholds; see references/errors.md")
            elif rel.get("max_steps_reached"):
                rep.add("FAIL", "relaxation stopped at nstep: continue from the last geometry")
            else:
                rep.add("WARN" if done else "FAIL", "relaxation not reported as converged")
            if rel.get("history_reset"):
                rep.add("WARN", f"bfgs history reset {rel['history_reset']} time(s)")
        if pw.get("max_force_ry_bohr") is not None:
            rep.add("INFO", f"largest atomic force {pw['max_force_ry_bohr']:.2e} Ry/bohr")
        if pw.get("dexx"):
            rep.add("INFO", f"EXX outer loops: {len(pw['dexx'])}, last dexx {pw['dexx'][-1]:.2e} Ry")
        if "EXX: WARNING: q-point mesh has been updated!" in text:
            rep.add("WARN", "EXX q-point mesh was changed by the code: check the 'EXX: q-point "
                    "mesh' line")
        if pw.get("gap_ev") is not None and pw.get("total_magnetization"):
            rep.add("INFO", "spin-polarised run: the printed HOMO/LUMO mixes spin channels; "
                    "read the gap per spin channel from the eigenvalues")
    elif prog == "PHONON":
        ph = parse_ph(text)
        res.update(ph)
        if ph["not_converged"]:
            rep.add("FAIL", f"{ph['not_converged']} linear-response cycle(s) not converged")
        if ph["negative_frequencies_cm1"]:
            worst = min(ph["negative_frequencies_cm1"])
            rep.add("WARN", f"imaginary (negative) frequencies, lowest {worst:.1f} cm-1: small "
                    "values at Gamma are ASR violations (apply asr), larger ones mean an "
                    "unconverged or unstable structure")
        if ph["q_points"]:
            rep.add("PASS", f"{len(ph['q_points'])} q-point(s) with frequencies")
    warns = parse_warnings(text)
    res["warnings"] = warns
    # Messages that QE prints routinely and that need no action are reported as INFO.
    routine = [w for w in warns if w.startswith("Threshold (ethr) on eigenvalues was too large")]
    warns_real = [w for w in warns if w not in routine]
    for w in routine:
        rep.add("INFO", w + " (routine: pw.x re-diagonalises; no action needed)")
    for w in warns_real[:12]:
        rep.add("WARN", w)
    if len(warns_real) > 12:
        rep.add("WARN", f"... {len(warns_real) - 12} more warnings (use --json)")
    if done and not any(l == "FAIL" for l, _ in rep.items):
        rep.add("PASS", "JOB DONE")
    return res, rep


ERROR_HINTS = [
    (r"S matrix not positive definite|cholesky", "cholesky / S matrix not positive definite"),
    (r"too many bands are not converged", "too many bands are not converged"),
    (r"eigenvectors failed to converge", "eigenvectors failed to converge"),
    (r"charge is wrong", "charge is wrong"),
    (r"overlap", "atoms overlap"),
    (r"not found", "file not found (pseudopotential, save directory)"),
    (r"inconsistent DFT|conflicting values", "inconsistent DFT between PPs / input_dft"),
    (r"DFT\+Hubbard input syntax", "DFT+Hubbard syntax changed in 7.1"),
    (r"could not find namelist", "namelist missing or misspelled"),
    (r"reading namelist|error reading", "error reading namelist"),
    (r"some starting_magnetization", "starting_magnetization must be set"),
    (r"too few bands", "too few bands"),
    (r"non-scf calculations", "hybrid nscf not allowed in 6.8"),
    (r"cannot recover|recover", "cannot recover"),
    (r"davcio|error writing|error opening", "I/O error (davcio, disk, outdir)"),
    (r"wrong number of columns", "ATOMIC_POSITIONS columns"),
    (r"bfgs", "bfgs failure"),
]


def error_hint(message: str) -> str | None:
    for pat, label in ERROR_HINTS:
        if re.search(pat, message, re.I):
            return label
    return None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Parse and check QE output files.")
    ap.add_argument("outputs", nargs="+")
    ap.add_argument("--json", action="store_true", help="full machine-readable result")
    ap.add_argument("--brief", action="store_true", help="one line per file")
    a = ap.parse_args(argv)
    code = 0
    allres = []
    for p in a.outputs:
        res, rep = analyse(p)
        res["status"] = rep.worst()
        res["checks"] = rep.as_dict()["items"]
        allres.append(res)
        code = max(code, rep.exit_code())
        if a.brief:
            e = res.get("final_energy_ry")
            print(f"{rep.worst():4s} {p}  E={e if e is not None else '-'} Ry  "
                  f"version={res.get('version', '?')}  done={res['job_done']}")
        elif not a.json:
            print(f"== {p}  ({res.get('program', '?')} v{res.get('version', '?')})")
            print(rep.text())
    if a.json:
        print(json.dumps(allres if len(allres) > 1 else allres[0], indent=1, default=str))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
