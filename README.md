# run-qe

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24841665.svg)](https://doi.org/10.5281/zenodo.24841665)

A Claude skill for setting up, running, checking and troubleshooting the **typical**
[Quantum ESPRESSO](https://www.quantum-espresso.org/) (QE) jobs, for **QE 6.8 and QE 7.5**
with the differences between them flagged. It works in Claude Code and in the Claude apps
(as an uploaded `.skill`), and it is machine-agnostic: nothing about your cluster is
hard-coded.

At the start of each job the skill asks how to run it:

- **directly**: hand-written `pw.x`/`ph.x`/... inputs from the bundled templates, run from the
  shell or through a generated SLURM script; or
- **via ASE**: preferably through [ase-cli-tools](https://github.com/almakhmudov/ase-cli-tools)
  (`sp run` / `relax run` with `--calculator espresso`), otherwise plain ASE
  (`ase.calculators.espresso`, `ase.io.espresso`).

## What it covers

| Area | Programs and features |
|---|---|
| pw.x | scf, relax, vc-relax, nscf, bands, short MD; spin-polarised, noncollinear, SOC; DFT+U (6.x namelist and 7.x HUBBARD card); hybrids (EXX/ACE, HSE06, PBE0); vdW (D2, D3, D3BJ, TS, MBD, XDM, vdW-DF, rVV10); slabs, charged slabs (`assume_isolated`, ESM), dipole correction; smearing |
| Post-processing | dos.x, projwfc.x (PDOS, Lowdin), bands.x, pp.x (density, potentials, STM, ELF), average.x (planar averages, work function) |
| Phonons | ph.x (Gamma, dispersion, IR/Raman where supported), q2r.x, matdyn.x, dynmat.x |
| Other | hp.x (Hubbard U from linear response), neb.x, Wannier interpolation (pw2wannier90.x, wannier90.x) |

Not covered yet (roadmap): EPW, CP, GW/BSE codes, TDDFPT/turbo, XSpectra, KCW, other plug-ins.

## Contents

```
SKILL.md              agent-facing workflow (the skill itself)
LEARNINGS.md          workarounds appended by the skill (scripts/record_learning.py)
references/           version differences, keyword tables per executable, job guides,
                      Wannier, pseudopotentials, SLURM, ASE route, errors
templates/            minimal inputs for each job, a Wannier chain, SLURM notes
scripts/              check_input.py, parse_output.py, make_slurm.py, pp_info.py,
                      record_learning.py, qeio.py (shared)
data/                 keyword tables (JSON) generated from QE's INPUT_*.def files,
                      the 6.8/7.5 diff, undocumented-but-read variables
tools/                generators for the tables (for new QE versions)
tests/                pytest suite and fixtures
config.example.yaml   site configuration (launcher, modules, partition, paths, ...)
```

## Scripts (Python 3.10+, standard library only)

```bash
python scripts/check_input.py pw.in --version 7.5 --pseudo-dir ~/pseudo   # pre-flight check
python scripts/parse_output.py pw.out --json                              # results and checks
python scripts/make_slurm.py --config config.yaml -N 1 --ntasks-per-node 32 -t 2:00:00 \
       --npool 4 --step pw.x:scf.in --step pw.x:nscf.in --step projwfc.x:projwfc.in -o job.sh
python scripts/pp_info.py ~/pseudo/*.UPF --cutoffs ~/pseudo/cutoffs.json   # UPF headers, md5
python scripts/make_slurm.py --step pw.x:scf.in --step pw.x:nscf.in --step wannier90pp:si.win \
       --step pw2wannier90.x:si.pw2wan --step wannier90.x:si.win -o wannier.sh  # Wannier chain
```

`check_input.py` validates keywords and values against the tables of the chosen version and
catches the conditions that make pw.x stop at start-up (missing namelists, species/positions
mismatches, spin settings, obsolete DFT+U syntax in 7.x, hybrid nscf in 6.8, ...). It reports no
FAIL on any in-scope input of the QE 6.8 and 7.5 test suites (pw.x, ph.x, pp.x, hp.x and the NEB
examples). Unfilled template placeholders such as `{NAT}` are reported as one clear FAIL; use
`--allow-placeholders` to check a template itself.

## Installation

**Claude Code**: copy or symlink the repository folder into your skills directory:

```bash
git clone <this repository> ~/src/run-qe
ln -s ~/src/run-qe ~/.claude/skills/run-qe
cp ~/src/run-qe/config.example.yaml ~/src/run-qe/config.yaml   # then edit (not committed)
```

**Claude apps**: upload `run-qe.skill` (a zip of this folder) in the skills settings, if your
organisation allows custom skills.

Requirements: Python 3.10 or newer; Quantum ESPRESSO 6.8 or 7.5 (other 6.x/7.x versions work with
the nearest table); optionally ASE (3.29 or later) and ase-cli-tools, Wannier90, SLURM.
Pseudopotentials are not included; the skill proposes files from the libraries listed in
`references/pseudopotentials.md` and downloads only with your approval.

## Limitations

- The keyword tables come from the documentation sources plus the Fortran namelist readers; the
  consistency checks cover common start-up failures, not physics. A PASS does not mean the
  calculation is converged or meaningful.
- Online QE documentation describes the latest version only; the version-specific statements here
  come from reading the 6.8 and 7.5 sources. Other versions may differ in details.
- Hybrid nscf/bands in 7.x and Wannier90 4.x with QE's pw2wannier90.x are documented from the
  sources and release notes, not from runs made for this repository.
- ASE behaviour is documented for ASE 3.29 (pinned by ase-cli-tools).
- With a flat, element-keyed `cutoffs.json`, `pp_info.py` shows the library cutoffs for every file
  of that element, even a file from another library; compare file names before relying on them.

## Roadmap

- More job types (EPW, TDDFPT, XSpectra, CP) and a QE 7.x minor-version table set.
- Physics-level checks (k-point density per reciprocal length, smearing versus gap, vacuum size).
- Integration with planned ase-cli-tools commands (nscf, bands, DOS, PDOS, phonons, NEB, Wannier,
  SLURM) and a capability probe.

## How to cite

To cite run-qe itself, use the DOI of the version you used; GitHub's "Cite this repository"
button (from `CITATION.cff`) gives the reference. Version 0.1.0:

> Makhmudov, A. (2026). run-qe (Version 0.1.0). Zenodo. https://doi.org/10.5281/zenodo.24841666

In a paper, cite the version you used, as above. To refer to the project as a whole (all versions,
always resolving to the latest), use the concept DOI https://doi.org/10.5281/zenodo.24841665.

Please also cite the codes and data you use:

- Quantum ESPRESSO: P. Giannozzi et al., J. Phys.: Condens. Matter 21, 395502 (2009);
  P. Giannozzi et al., J. Phys.: Condens. Matter 29, 465901 (2017);
  P. Giannozzi et al., J. Chem. Phys. 152, 154105 (2020).
- Wannier90: G. Pizzi et al., J. Phys.: Condens. Matter 32, 165902 (2020).
- ASE: A. H. Larsen et al., J. Phys.: Condens. Matter 29, 273002 (2017).
- Pseudopotentials: the library and version used, for example SSSP (G. Prandini et al.,
  npj Comput. Mater. 4, 72 (2018)), PseudoDojo (M. J. van Setten et al., Comput. Phys. Commun. 226,
  39 (2018)), SG15 (M. Schlipf and F. Gygi, Comput. Phys. Commun. 196, 36 (2015)), GBRV
  (K. F. Garrity et al., Comput. Mater. Sci. 81, 446 (2014)), PSlibrary (A. Dal Corso, Comput.
  Mater. Sci. 95, 337 (2014)).

## Licence

MIT (see `LICENSE`). Quantum ESPRESSO itself is distributed under the GNU GPL. Material taken
from QE is kept small and attributed: keyword data extracted from its `INPUT_*.def`
documentation sources (`data/`, `references/keywords_*.md`), short excerpts of error messages
with their source locations, and four unmodified QE test-suite output files used only as test
fixtures (`tests/fixtures/README.md`). The input templates were written for this repository.
