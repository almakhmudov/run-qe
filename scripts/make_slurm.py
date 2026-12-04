#!/usr/bin/env python3
"""Generate a machine-agnostic SLURM job script (or a local run script) for QE.

Nothing about the cluster is hard-coded: partition, account, QoS, modules,
environment lines, the MPI launcher and the QE bin directory come from a
small config file (see config.example.yaml) and/or the command line.
Command-line values win over the config file.

A job is one or more steps run in order in the same allocation. Each step is
"executable:input[:output]" (output defaults to input with .out). After every
step the script checks the output and stops the chain if the step did not end
with JOB DONE (where the program prints it) or reports an unconverged SCF, so
later steps never run on an invalid density.

Usage
-----
    python make_slurm.py --config site.yaml --job-name si_scf \
        --nodes 1 --ntasks-per-node 32 --time 02:00:00 \
        --step pw.x:scf.in --npool 4 > job.sh

    # scf, nscf, projwfc chain with a 2-hour limit and a clean-stop margin
    python make_slurm.py --config site.yaml --job-name si_pdos -N 1 -n 32 -t 2:00:00 \
        --step pw.x:scf.in --step pw.x:nscf.in --step projwfc.x:projwfc.in

    # job array over prepared directories listed in dirs.txt
    python make_slurm.py --config site.yaml --job-name scan --array-file dirs.txt \
        --step pw.x:scf.in -N 1 -n 16 -t 1:00:00

    # no scheduler: a local script with mpirun
    python make_slurm.py --local --ntasks 4 --step pw.x:scf.in

Validation (PASS/WARN/FAIL on stderr): ntasks divisible by nimage x npool;
-nd a square number not larger than the ranks per pool; OpenMP threads set
from --cpus-per-task; missing partition/account reported as WARN, not guessed.
"""
from __future__ import annotations

import argparse
import math
import re
import shlex
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import qeio  # noqa: E402

# Programs that print "JOB DONE" through QE's environment module.
JOB_DONE_PROGRAMS = {"pw.x", "ph.x", "pp.x", "projwfc.x", "dos.x", "bands.x",
                     "hp.x", "neb.x", "pw2wannier90.x", "open_grid.x"}
# Programs that accept the QE parallel flags.
PARALLEL_FLAGS = {"pw.x": "nimage npool nband ntg ndiag", "ph.x": "nimage npool",
                  "neb.x": "nimage npool nband ntg ndiag", "hp.x": "npool",
                  "projwfc.x": "npool", "pp.x": "", "dos.x": "", "bands.x": "npool",
                  "pw2wannier90.x": "", "open_grid.x": "", "q2r.x": "",
                  "matdyn.x": "", "dynmat.x": "", "average.x": "", "wannier90.x": ""}
SERIAL_PROGRAMS = {"q2r.x", "matdyn.x", "dynmat.x", "average.x", "bands.x_serial"}


SAFE_NAME = re.compile(r"[A-Za-z0-9_.+][A-Za-z0-9_.+/-]*")


def parse_step(spec: str) -> dict:
    parts = spec.split(":")
    if len(parts) < 2:
        raise ValueError(f"step {spec!r} must be executable:input[:output]")
    exe, inp = parts[0], parts[1]
    if len(parts) > 2 and parts[2]:
        out = parts[2]
    elif Path(inp).suffix == ".in":
        out = str(Path(inp).with_suffix(".out"))
    else:
        out = inp + ".out"          # si.pw2wan -> si.pw2wan.out (no clash with si.out)
    for label, name in (("executable", exe), ("input", inp), ("output", out)):
        if not SAFE_NAME.fullmatch(name or ""):
            raise ValueError(
                f"step {spec!r}: {label} {name!r} must be a plain file name (letters, digits, "
                "'.', '_', '+', '-', '/'; no spaces, no leading '-'). For the Wannier90 "
                "pre-processing step use wannier90pp:seed.win")
    return {"exe": exe, "input": inp, "output": out}


def merge(cfg: dict, args: argparse.Namespace) -> dict:
    """Combine config sections and CLI arguments (CLI wins)."""
    site = dict(cfg.get("site", {}) or {})
    sl = dict(cfg.get("slurm", {}) or {})
    qe = dict(cfg.get("qe", {}) or {})
    par = dict(cfg.get("parallel", {}) or {})
    for k in ("partition", "account", "qos", "time", "nodes", "ntasks", "ntasks_per_node",
              "cpus_per_task", "mem", "mem_per_cpu", "exclusive", "hint_nomultithread",
              "constraint", "signal_minutes"):
        v = getattr(args, k, None)
        if v not in (None, False):
            sl[k] = v
    for k in ("npool", "ndiag", "ntg", "nimage", "nband"):
        v = getattr(args, k, None)
        if v is not None:
            par[k] = v
    if args.launcher:
        site["launcher"] = args.launcher
    if args.qe_bin:
        qe["bin_dir"] = args.qe_bin
    return {"site": site, "slurm": sl, "qe": qe, "parallel": par}


def total_ranks(sl: dict) -> int | None:
    if sl.get("ntasks"):
        return int(sl["ntasks"])
    if sl.get("nodes") and sl.get("ntasks_per_node"):
        return int(sl["nodes"]) * int(sl["ntasks_per_node"])
    return None


def validate(m: dict, steps: list[dict], rep: qeio.Report, local: bool) -> None:
    sl, par = m["slurm"], m["parallel"]
    n = total_ranks(sl)
    if not local:
        for k in ("partition", "account"):
            if not sl.get(k):
                rep.add("WARN", f"no {k} given: the script relies on the site default; add "
                        f"it to the config file or pass --{k}")
        if not sl.get("time"):
            rep.add("FAIL", "no wall time (--time): QE cannot stop cleanly without knowing it")
    if n is None:
        rep.add("FAIL", "number of MPI ranks unknown: give --ntasks or --nodes and "
                "--ntasks-per-node")
        return
    ni, nk = int(par.get("nimage", 1) or 1), int(par.get("npool", 1) or 1)
    nb, nt = int(par.get("nband", 1) or 1), int(par.get("ntg", 1) or 1)
    if n % (ni * nk) != 0:
        rep.add("FAIL", f"{n} ranks are not divisible by nimage x npool = {ni * nk}")
    else:
        per_pool = n // (ni * nk)
        if per_pool % nb != 0:
            rep.add("WARN", f"ranks per pool ({per_pool}) not divisible by nband ({nb})")
        nd = par.get("ndiag")
        if nd:
            r = int(round(math.sqrt(int(nd))))
            if r * r != int(nd):
                rep.add("FAIL", f"-nd {nd} is not a square number")
            elif int(nd) > per_pool // max(nb, 1):
                rep.add("FAIL", f"-nd {nd} exceeds the ranks available per pool ({per_pool})")
        rep.add("PASS", f"{n} MPI ranks: {ni} image(s) x {nk} pool(s) x {per_pool} ranks "
                f"per pool (task groups {nt}, band groups {nb})")
    cpt = int(sl.get("cpus_per_task") or 1)
    if cpt > 1:
        rep.add("INFO", f"OpenMP: OMP_NUM_THREADS={cpt} per rank (needs an OpenMP build)")
    for s in steps:
        if s["exe"] in SERIAL_PROGRAMS:
            rep.add("INFO", f"{s['exe']} is serial: it will be started on 1 rank")
        if nk > 1 and s["exe"] in ("pw2wannier90.x", "open_grid.x"):
            rep.add("INFO", f"{s['exe']}: run without pools (pools unsupported or only for "
                    "unpolarised cases)")


def _flags(exe: str, par: dict) -> str:
    allowed = PARALLEL_FLAGS.get(exe, "").split()
    short = {"nimage": "-ni", "npool": "-nk", "nband": "-nb", "ntg": "-nt", "ndiag": "-nd"}
    out = []
    for k in ("nimage", "npool", "nband", "ntg", "ndiag"):
        v = par.get(k)
        if k in allowed and v and int(v) > 1:
            if k in ("nimage",) and exe not in ("neb.x", "ph.x"):
                continue
            out.append(f"{short[k]} {int(v)}")
    return " ".join(out)


def launcher_cmd(m: dict, exe: str, local: bool, n: int | None) -> str:
    site, sl = m["site"], m["slurm"]
    launcher = site.get("launcher") or ("mpirun" if local else "srun")
    if exe in SERIAL_PROGRAMS or exe == "wannier90.x_serial":
        return ""
    if launcher == "srun":
        extra = site.get("srun_flags") or ""
        cpt = sl.get("cpus_per_task")
        cpu = f" --cpus-per-task={int(cpt)}" if cpt else ""
        return f"srun{cpu} {extra}".rstrip() + " "
    if launcher in ("mpirun", "mpiexec"):
        nflag = f"-np {n}" if n else ""
        extra = site.get("mpirun_flags") or ""
        return f"{launcher} {nflag} {extra}".replace("  ", " ").rstrip() + " "
    if launcher == "none":
        return ""
    return launcher.rstrip() + " "


def render(m: dict, steps: list[dict], job_name: str, local: bool,
           array_file: str | None = None, dependency: str | None = None) -> str:
    site, sl, qe, par = m["site"], m["slurm"], m["qe"], m["parallel"]
    n = total_ranks(sl)
    L = ["#!/bin/bash"]
    if not local:
        L.append(f"#SBATCH --job-name={job_name}")
        for key, flag in (("partition", "partition"), ("account", "account"), ("qos", "qos"),
                          ("nodes", "nodes"), ("ntasks", "ntasks"),
                          ("ntasks_per_node", "ntasks-per-node"),
                          ("cpus_per_task", "cpus-per-task"), ("mem", "mem"),
                          ("mem_per_cpu", "mem-per-cpu"), ("time", "time"),
                          ("constraint", "constraint")):
            if sl.get(key) not in (None, "", False):
                L.append(f"#SBATCH --{flag}={sl[key]}")
        if sl.get("exclusive"):
            L.append("#SBATCH --exclusive")
        if sl.get("hint_nomultithread"):
            L.append("#SBATCH --hint=nomultithread")
        out_pat = "%x_%A_%a.out" if array_file else "%x_%j.out"
        L.append(f"#SBATCH --output={out_pat}")
        if array_file:
            nlines = sum(1 for ln in Path(array_file).read_text().splitlines() if ln.strip())
            thr = sl.get("array_throttle")
            L.append(f"#SBATCH --array=1-{nlines}" + (f"%{thr}" if thr else ""))
        if dependency:
            L.append(f"#SBATCH --dependency={dependency}")
        if sl.get("signal_minutes"):
            L.append(f"#SBATCH --signal=B:USR1@{int(sl['signal_minutes']) * 60}")
        for extra in (sl.get("extra_directives") or []):
            L.append(f"#SBATCH {extra}")
    L += ["", "# generated by run-qe/scripts/make_slurm.py; edit freely", "set -uo pipefail", ""]
    for mod_line in (site.get("setup_lines") or []):
        L.append(str(mod_line))
    mods = site.get("modules") or []
    if mods:
        L.append("module purge" if site.get("module_purge", True) else "")
        L.append("module load " + " ".join(str(x) for x in mods))
    cpt = int(sl.get("cpus_per_task") or 1)
    L.append(f"export OMP_NUM_THREADS={cpt}")
    if cpt > 1:
        L += ["export OMP_PLACES=cores", "export OMP_PROC_BIND=close"]
    if not local and site.get("launcher", "srun") == "srun" and sl.get("cpus_per_task"):
        L.append("export SRUN_CPUS_PER_TASK=$SLURM_CPUS_PER_TASK  # Slurm 22.05-23.02 needs this")
    if qe.get("pseudo_dir"):
        L.append(f"export ESPRESSO_PSEUDO={shlex.quote(str(qe['pseudo_dir']))}")
    if qe.get("tmpdir"):
        L.append(f"export ESPRESSO_TMPDIR={shlex.quote(str(qe['tmpdir']))}")
    bindir = qe.get("bin_dir")
    L.append(f"QE_BIN={shlex.quote(str(bindir))}" if bindir else
             'QE_BIN="$(dirname "$(command -v pw.x)")"  # set qe.bin_dir in the config to pin a build')
    if qe.get("wannier90_bin"):
        L.append(f"W90_BIN={shlex.quote(str(qe['wannier90_bin']))}")
    L.append("")
    if array_file:
        L += [f'WORKDIR=$(sed -n "${{SLURM_ARRAY_TASK_ID}}p" {shlex.quote(array_file)})',
              'cd "$WORKDIR" || exit 1', ""]
    L += ["check_step() {",
          "  # $1 output file, $2 1 if the program prints JOB DONE",
          '  if grep -q "convergence NOT achieved" "$1"; then',
          '    echo "run-qe: SCF not converged in $1, stopping the chain" >&2; exit 2; fi',
          '  if grep -q "Error in routine" "$1"; then',
          '    echo "run-qe: QE error in $1:" >&2; grep -A2 "Error in routine" "$1" >&2; exit 3; fi',
          '  if [ "$2" = 1 ] && ! grep -q "JOB DONE" "$1"; then',
          '    echo "run-qe: $1 has no JOB DONE (killed or out of time?)" >&2; exit 4; fi',
          "}", ""]
    if sl.get("signal_minutes") and not local:
        L += ["# On USR1 (sent before the time limit) ask QE for a clean stop: it writes",
              "# restart files; resubmit with restart_mode='restart' (ph.x: recover=.true.).",
              "request_clean_stop() {",
              "  for f in *.in; do",
              "    p=$(sed -n \"s/^ *prefix *= *[\\\"']\\([^\\\"']*\\).*/\\1/Ip\" \"$f\" | head -1)",
              "    [ -n \"$p\" ] && touch \"$p.EXIT\"",
              "  done",
              "  echo \"run-qe: USR1 received, clean stop requested\" >&2",
              "}",
              "trap request_clean_stop USR1", ""]
    for s in steps:
        exe = s["exe"]
        cmd = launcher_cmd(m, exe, local, n)
        flags = _flags(exe, par)
        prog = f'"$QE_BIN/{exe}"' if exe != "wannier90.x" else f'"${{W90_BIN:-$QE_BIN}}/{exe}"'
        if exe == "wannier90.x":
            if not qe.get("wannier90_mpi"):
                # a serial wannier90.x must not be started on every rank
                cmd = "srun -n 1 " if cmd.startswith("srun") else ""
            seed = Path(s["input"]).stem
            pp = " -pp" if s.get("pp") else ""
            L.append(f"# Wannier90 step ({'pre-processing, writes .nnkp' if pp else 'Wannierisation'})")
            log = f"{seed}.w90pp.log" if pp else f"{seed}.w90.log"
            L.append(f"{cmd}{prog}{pp} {shlex.quote(seed)} > {log} 2>&1 &")
            L.append("wait $!")
            L.append(f'[ $? -eq 0 ] || {{ echo "run-qe: wannier90.x failed" >&2; exit 5; }}')
        else:
            L.append(f"# {exe} {s['input']}")
            redirect = f"-input {shlex.quote(s['input'])}" if exe not in SERIAL_PROGRAMS \
                else f"< {shlex.quote(s['input'])}"
            if exe in ("average.x",):
                redirect = f"< {shlex.quote(s['input'])}"
            L.append(f"{cmd}{prog} {flags + ' ' if flags else ''}{redirect} > "
                     f"{shlex.quote(s['output'])} 2>&1 &")
            L.append("wait $!")
            L.append(f"check_step {shlex.quote(s['output'])} "
                     f"{1 if exe in JOB_DONE_PROGRAMS else 0}")
        L.append("")
    L.append('echo "run-qe: all steps finished"')
    return "\n".join(L) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Generate a SLURM or local run script for QE.")
    ap.add_argument("--config", help="YAML (or JSON) site config, see config.example.yaml "
                    "(default: $RUN_QE_CONFIG, then config.yaml next to the skill)")
    ap.add_argument("--job-name", default="qe")
    ap.add_argument("--step", action="append", required=True,
                    help="executable:input[:output]; repeat for a chain. For Wannier90 use "
                         "wannier90.x:seed.win (main run) or wannier90pp:seed.win (-pp)")
    ap.add_argument("--local", action="store_true", help="plain shell script, no #SBATCH")
    ap.add_argument("-N", "--nodes", type=int)
    ap.add_argument("-n", "--ntasks", type=int)
    ap.add_argument("--ntasks-per-node", type=int)
    ap.add_argument("-c", "--cpus-per-task", type=int)
    ap.add_argument("-t", "--time")
    ap.add_argument("-p", "--partition")
    ap.add_argument("-A", "--account")
    ap.add_argument("-q", "--qos")
    ap.add_argument("--mem")
    ap.add_argument("--mem-per-cpu")
    ap.add_argument("--constraint")
    ap.add_argument("--exclusive", action="store_true")
    ap.add_argument("--hint-nomultithread", action="store_true")
    ap.add_argument("--signal-minutes", type=int,
                    help="send USR1 this many minutes before the limit and touch prefix.EXIT")
    ap.add_argument("--npool", "-nk", type=int)
    ap.add_argument("--ndiag", "-nd", type=int)
    ap.add_argument("--ntg", "-nt", type=int)
    ap.add_argument("--nband", "-nb", type=int)
    ap.add_argument("--nimage", "-ni", type=int)
    ap.add_argument("--launcher", help="srun | mpirun | mpiexec | none | custom prefix")
    ap.add_argument("--qe-bin", help="directory with pw.x etc.")
    ap.add_argument("--array-file", help="text file with one working directory per line")
    ap.add_argument("--dependency", help="e.g. afterok:123456")
    ap.add_argument("-o", "--output", help="write the script here (default: stdout)")
    a = ap.parse_args(argv)
    import os
    cfg_path = a.config or os.environ.get("RUN_QE_CONFIG")
    default_cfg = Path(__file__).resolve().parent.parent / "config.yaml"
    if not cfg_path and default_cfg.exists():
        cfg_path = str(default_cfg)
    cfg = qeio.load_config(cfg_path) if cfg_path else {}
    if cfg_path:
        print(f"INFO config: {cfg_path}", file=sys.stderr)
    m = merge(cfg, a)
    steps = []
    for spec in a.step:
        try:
            if spec.startswith("wannier90pp:"):
                st = parse_step("wannier90.x:" + spec.split(":", 1)[1])
                st["pp"] = True
                st["output"] = Path(st["input"]).stem + ".w90pp.log"
            else:
                st = parse_step(spec)
        except ValueError as exc:
            print(f"FAIL {exc}\nRESULT FAIL (script not written)", file=sys.stderr)
            return 1
        steps.append(st)
    rep = qeio.Report()
    validate(m, steps, rep, a.local)
    print(rep.text(), file=sys.stderr)
    if rep.worst() == "FAIL":
        print("RESULT FAIL (script not written)", file=sys.stderr)
        return 1
    script = render(m, steps, a.job_name, a.local, a.array_file, a.dependency)
    if a.output:
        Path(a.output).write_text(script)
        Path(a.output).chmod(0o755)
        print(f"wrote {a.output}", file=sys.stderr)
    else:
        sys.stdout.write(script)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
