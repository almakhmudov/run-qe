---
name: run-qe
description: Set up, run, check and troubleshoot typical Quantum ESPRESSO jobs for QE 6.8 and QE 7.5 (differences flagged), either directly (hand-written pw.x/ph.x/... inputs, shell or SLURM) or via ASE and the ase-cli-tools CLI. Covers pw.x scf, relax, vc-relax, nscf, bands, short MD, spin-polarised, noncollinear/SOC, DFT+U (6.x namelist and 7.x HUBBARD card), hybrids (EXX/ACE, HSE06), vdW (D2/D3/D3BJ, vdW-DF, rVV10), slabs and charged slabs (assume_isolated, ESM, dipole correction), smearing; dos.x, projwfc.x, bands.x, pp.x, average.x (work function); ph.x, q2r.x, matdyn.x, dynmat.x; hp.x; neb.x; Wannier interpolation (pw2wannier90.x, wannier90.x). Use when asked to write or check a QE input, choose pseudopotentials or cutoffs, generate a SLURM script for QE, parse a QE output, explain a QE error, or run a QE workflow (bands, DOS, PDOS, phonons, Hubbard U, NEB, Wannier bands).
---

# run-qe

Runs the **typical** Quantum ESPRESSO jobs reliably on any machine. The skill carries keyword
tables for QE 6.8 and 7.5 (generated from the `INPUT_*.def` sources), version differences,
templates, error explanations with their source lines, and four standard-library scripts
(Python 3.10+) that print `PASS` / `INFO` / `WARN` / `FAIL`:

```bash
S=<this skill's folder>/scripts          # e.g. ~/.claude/skills/run-qe/scripts
python3 $S/check_input.py  pw.in --version 7.5 [--pseudo-dir DIR]   # pre-flight
python3 $S/pp_info.py      DIR/*.UPF [--cutoffs library.json]       # UPF headers, md5
python3 $S/make_slurm.py   --config config.yaml --step pw.x:scf.in ... > job.sh
python3 $S/parse_output.py scf.out [--json]                          # results and checks
python3 $S/record_learning.py --title ... --what ... --fix ...       # append to LEARNINGS.md
```

Out of scope (say so and stop): EPW, CP, GW/BSE codes, TDDFPT/turbo, XSpectra, KCW, other
plug-ins. Read `LEARNINGS.md` before a job: it holds workarounds found in earlier runs.

## Site setup (once per machine)

Nothing about the machine is assumed. Copy `config.example.yaml` to `config.yaml` (or point
`RUN_QE_CONFIG` at a file) and fill in what applies: launcher (srun/mpirun), modules or setup
lines, partition, account, QoS, QE bin directory, pseudo directory, scratch directory, default
parallel flags, the ase-cli-tools command. If there is no config, **ask** the user for these;
never guess partitions, accounts or paths. Command-line options of the scripts override the file.

## Workflow

### 1. Clarify the job
Ask only for what is missing: the system (structure file or description), the property wanted,
the level of theory (functional, spin, U, SOC, vdW), the QE version available, where it runs
(laptop, cluster), and accuracy and time budget. Map the request to a job file:

| Request | Read |
|---|---|
| energy, forces, relaxation, cell, MD | `references/jobs_scf_relax_md.md` |
| band structure, DOS, PDOS, Lowdin | `references/jobs_bands_dos_pdos.md` |
| magnetic, noncollinear, SOC | `references/jobs_magnetism_soc.md` |
| DFT+U, Hubbard U from linear response | `references/jobs_dftu_hp.md` |
| HSE06, PBE0, hybrid bands | `references/jobs_hybrid.md` |
| dispersion | `references/jobs_vdw.md` |
| slabs, 2D, charged cells, work function | `references/jobs_slabs_surfaces.md` |
| densities, potentials, STM, ELF, planar averages | `references/jobs_postprocessing_pp.md` |
| phonons, IR/Raman, dispersion | `references/jobs_phonons.md` |
| reaction paths | `references/jobs_neb.md` |
| Wannier interpolation | `references/wannier.md` |

### 2. Ask which route
Ask the user at the start of each job:
- **Direct QE**: write the inputs from `templates/`, run with a local command or a SLURM script
  from `make_slurm.py`. Needed for everything beyond scf/relax.
- **Via ASE**: preferably `ase-cli-tools` (scf with `sp run`, positions-only relax with
  `relax run`), otherwise plain ASE (`ase.calculators.espresso`, `ase.io.espresso`).
  Run the capability check in `references/ase_route.md` first, and keep its caveats in mind:
  no k-points means `K_POINTS gamma`, unknown `--input` keys are dropped silently, ASE
  relaxations restart pw.x each step, no HUBBARD card from the CLI.

### 3. Detect the QE version and pick the keyword set
- From an existing output: first line `Program PWSCF v.X.Y starts ...`
  (`check_input.py --qe-output old.out` reads it).
- Otherwise: `echo | pw.x 2>&1 | head -20` prints the header; on clusters load the module first.
- 6.x uses the 6.8 tables, 7.x the 7.5 tables. Read `references/version_differences.md` when the
  job touches DFT+U, hybrids with nscf/bands, phonons with D3, diagonalisation, MBD, MD
  thermostats or Wannier inputs. Keyword details: `references/keywords_<exe>.md`.

### 4. Functional and pseudopotentials
- Follow `references/pseudopotentials.md`. Default for PBE/PBEsol solids: SSSP (pin the
  version; 1.3.0 is stable, 2.0 is alpha). NC (PseudoDojo) when the job needs hybrid forces,
  reduced `ecutfock`, Raman, meta-GGA or TS-vdW; fully relativistic PPs for SOC; PPs with
  pseudo-atomic wavefunctions (PP_CHI) for projwfc.x, Hubbard projectors and `atom_proj`.
  Hybrids use PBE (or BLYP for B3LYP) PPs with `input_dft`.
- Check what is already on disk with `pp_info.py` (type, FR/SR, functional, Z_valence, atomic
  wavefunctions, suggested cutoffs, md5).
- **If PPs are missing**: propose the exact files and their source (library, version, URL).
  **Download only after the user explicitly approves.** Afterwards run `pp_info.py` on the files
  and compare element, functional, Z_valence, relativistic type and PP type with what was
  proposed, and the md5 with the library JSON where one is published. Never commit PP files to
  the repository.
- Cutoffs: start from the library values (maximum over elements); converge for the target
  quantity.

### 5. Write the inputs (or the ASE command)
- Start from the template for the job; fill placeholders; set `prefix`, `outdir` and
  `pseudo_dir` explicitly and keep them identical along a chain.
- Version-specific syntax: DFT+U (`pw_dftu_7x.in` / `pw_dftu_68.in`); hybrids with nscf
  (7.x only); `vdw_corr='mbd'` (7.x).
- For the ASE route, write the command or script and also save the generated `espresso.pwi`
  for checking.

### 6. Pre-flight checks
```bash
python3 $S/check_input.py pw.in --version 7.5 --pseudo-dir PSEUDO
```
Fix every FAIL. Read the WARNs (undocumented keywords, values outside the documented set,
smearing without degauss, missing outdir). Then think through what the script cannot see:
- units of positions and cell; atoms closer than they should be (also across periodic images);
- spin state and starting moments; charge; whether the system is metallic;
- k-mesh, cutoffs and smearing appropriate and converged (or a convergence test is planned);
- the same settings for every system and reference in an energy difference;
- memory: a short dry run (`electron_maxstep = 1`, or `nstep = 0` for relax) prints
  "Estimated max dynamical RAM";
- for chains: same prefix/outdir; nscf/bands/ph.x/pp.x read the scf save directory.

### 7. Run command or SLURM script
- Local: `mpirun -np N pw.x -nk K -input pw.in > pw.out` (or `make_slurm.py --local`).
- Cluster: `make_slurm.py --config config.yaml --job-name NAME -N 1 --ntasks-per-node 32
  -t 04:00:00 --npool 4 --step pw.x:scf.in [--step ...] -o job.sh` (Wannier chain:
  `--step wannier90pp:seed.win` for `-pp`, then `pw2wannier90.x:seed.pw2wan`,
  `wannier90.x:seed.win`), then show the script to the
  user before `sbatch`. Each chain step stops the job if the previous step had no `JOB DONE`, an
  error block, or an unconverged SCF. `--signal-minutes 10` gives a clean stop
  (`prefix.EXIT`) before the time limit. Arrays: `--array-file dirs.txt`. Dependencies:
  `--dependency afterok:ID`.
- Parallel flags: `-nk` divides the ranks and ideally the k-points; ranks per pool at most nr3;
  `-nd` square and only for hundreds of bands; `-ni` for neb.x/ph.x. See `references/slurm.md`.
- Ask before submitting jobs or deleting anything on the user's machine or cluster.

### 8. Parse and check the output
```bash
python3 $S/parse_output.py pw.out            # or --json, or --brief for many files
```
FAIL means: error block, no JOB DONE, SCF not converged, relaxation not converged. Also check
by hand what matters for the question: final energy and its convergence; forces and stress;
magnetisation (total and absolute) against the intended state; gaps per spin channel; smearing
contribution; for hybrids the final dexx and the EXX q-mesh line; for phonons negative
frequencies; that a relaxed structure is still the intended chemistry. Report numbers parsed from
files, never typed by hand, and say which file each came from.

### 9. Troubleshoot
Look up the error in `references/errors.md` (message, source line, cause, fix). Typical fixes:
cholesky/S-matrix (geometry, PP, `diagonalization='cg'`, pools for small cells); SCF not
converging (smearing and bands for metals, lower `mixing_beta`, `local-TF` for slabs, better
starting moments); `too many bands are not converged` in nscf (looser `conv_thr`, fewer bands);
DFT+U syntax (7.1); PP not found; namelist errors (spelling, `!` comments only, order, `&IONS` /
`&CELL`). Change one thing at a time; keep failed outputs, renamed.
When a workaround is found that is not in the references, append it:
`python3 $S/record_learning.py --title ... --qe 7.5 --what ... --fix ...`.

## Gotchas

- Hybrid total energies: check size and symmetry consistency before trusting them; a good gap
  does not prove a good total energy (`references/jobs_hybrid.md`).
- Hybrid relaxations need NC PPs; `ecutfock` only works with NC; `vcut_ws` stops for
  non-orthogonal cells; read the printed EXX q-mesh.
- 6.8 refuses hybrid nscf/bands; 7.x accepts them but validate; Wannier interpolation is the
  robust route.
- DFT+U syntax changed in 7.1; ppcg is documented but rejected in 7.5.
- `has_wfc` in UPF v2 headers means all-electron wavefunctions, not the PP_CHI that projwfc.x
  needs; `pp_info.py` reports `atomic_wfc` from `number_of_wfc`/PP_CHI.
- Spin-polarised output: "highest occupied, lowest unoccupied level" mixes spin channels.
- Work functions from `pp.x plot_num=11`: the code adds the dipole-correction sawtooth when the
  scf used `tefield`/`dipfield` (both versions), so the vacuum should be flat on each side; if it
  is sloped, check the dipole-correction set-up before trusting any vacuum level.
- ph.x cannot start from a vc-relax or a Gamma-tricks scf; Raman needs NC.
- pw2wannier90.x: full k-grid with nosym/noinv in the nscf, identical to the .win list; no pools
  in 6.8 (7.5 allows pools except with `wan_mode='library'` or Gamma tricks).
- ASE: `kpts=None` means Gamma tricks; unknown keys vanish silently; empty `&FCP`/`&RISM` are
  written.
- Do not let two jobs share `outdir` and `prefix`. Never two-way sync run folders between a
  laptop and a cluster; upload inputs, download outputs.
- Since 7.0 a non-converged SCF did not always give a non-zero exit code (fixed in 7.2): always
  parse the output instead of trusting the exit status.

## Files

- `references/`: version differences, per-executable keyword tables (`keywords_*.md`), job
  guides (`jobs_*.md`), `wannier.md`, `pseudopotentials.md`, `slurm.md`, `ase_route.md`,
  `errors.md`.
- `templates/`: minimal inputs for every job above, Wannier chain, SLURM notes.
- `data/`: `keywords_<exe>_<version>.json`, `keywords_diff_6.8_7.5.json`,
  `undocumented_<version>.json` (read by the code but not documented).
- `tools/`: `extract_keywords.py`, `extract_namelists_src.py`, `make_keyword_refs.py` to
  regenerate the tables for a new QE version (see `CONTRIBUTING.md`).

## Citation

Cite Quantum ESPRESSO (Giannozzi et al., J. Phys.: Condens. Matter 21, 395502 (2009); 29,
465901 (2017); J. Chem. Phys. 152, 154105 (2020)), Wannier90 if used (Pizzi et al., J. Phys.:
Condens. Matter 32, 165902 (2020)), ASE if used (Larsen et al., J. Phys.: Condens. Matter 29,
273002 (2017)), and the pseudopotential library and version used (`references/pseudopotentials.md`).
