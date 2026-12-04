# Route via ASE: ase-cli-tools first, plain ASE as fallback

At the start of each job the skill asks: run QE directly (hand-written inputs, shell or SLURM) or
via ASE. Prefer the user's `ase-cli-tools` CLI when it covers the job; otherwise use plain ASE
(`ase.calculators.espresso`, `ase.io.espresso`). Facts below were read from ase-cli-tools 0.1.0
(commit 6a5916a) and the ASE 3.29.0 source; ASE 3.30.0 (27 November 2026) is current.

## Capability check (run every time)
```bash
ase-cli-tools --help                 # present?
python -c "import cli, ase; print(cli.__version__, ase.__version__)"   # no --version flag in 0.1.0
ase-cli-tools sp run --help | grep -q -- "--pseudo-dir" && echo QE_SUPPORT
```
If the package version is newer than the one documented here, read its `--help` (and README)
and prefer it; see the proposal file for planned commands (nscf, bands, dos, pdos, phonons, neb,
wannier, slurm) and a planned `ase-cli-tools capabilities --json` probe.

## What ase-cli-tools 0.1.0 can run with QE

| Job | ase-cli-tools | Command |
|---|---|---|
| scf (energy, forces, stress) | yes | `ase-cli-tools sp run --calculator espresso -s struct.cif --command "srun pw.x -nk 4" --pseudo-dir PSEUDO --pseudo "Si=Si.pbe-n-rrkjus_psl.1.0.0.UPF" --ecutwfc 30 --ecutrho 240 --kpts "6 6 6" --input "occupations=smearing" --input "degauss=0.01" -o run_sp.py --run` |
| relax (positions only, ASE optimiser) | yes | `ase-cli-tools relax run --calculator espresso ... --optimizer bfgs --fmax 0.02 -n 200` (eV/A) |
| spin, charge | yes | `--multiplicity 3` sets `nspin=2`, `tot_magnetization=2`; `--charge 1` sets `tot_charge` (override with `--input`) |
| short MD | technically (`md run --calculator espresso`) | each step is a new pw.x run; prefer pw.x `calculation='md'` |
| vc-relax, nscf, bands, DOS, PDOS, pp.x, phonons, hp.x, NEB, Wannier, SLURM scripts | no | plain ASE or direct route |

Flags: `--pseudo` (repeat per element, required), `--pseudo-dir` and `--command` together or
neither (otherwise ASE's config file `[espresso] command, pseudo_dir`), `--ecutwfc` required,
`--kpts "k1 k2 k3"` (omit = Gamma tricks, see below), `--input key=value` (repeat; types
inferred), `--cell`, `--pbc`, `--stdout` to print the generated script, `--run` to execute it.
The wizard (`ase-cli-tools` with no arguments) proposes ecutwfc 60 and ecutrho 480 Ry (SSSP
efficiency style dual 8); converge for your system.

## Caveats (ASE 3.29 behaviour; they apply to both routes via ASE)
- Omitting k-points writes `K_POINTS gamma` (Gamma tricks): half the cost, but incompatible
  with ph.x, noncollinear runs and some post-processing. Use `--kpts "1 1 1"` for a plain
  Gamma point.
- Flat keywords unknown to ASE's key list are dropped **silently** (no warning). A typo in
  `--input` vanishes. Check the written `espresso.pwi` with `scripts/check_input.py` (or use
  `--stdout` and inspect).
- ASE always writes `ibrav = 0`, CELL_PARAMETERS and positions in angstrom, and empty `&IONS`,
  `&CELL`, `&FCP`, `&RISM` namelists. QE 6.8 reads `&FCP` only when `lfcp` is set and does not
  know `&RISM`: expect harmless "Warning: card ... ignored" lines (from the 6.8 card reader;
  confirm on first use).
- No HUBBARD or other extra cards from the CLI; plain ASE accepts
  `additional_cards=["HUBBARD (ortho-atomic)", "U Fe-3d 4.0"]`.
- ASE relaxations restart pw.x from scratch at every optimiser step (no wavefunction reuse
  unless outdir is kept), so they cost more than pw.x BFGS. For production use the direct route
  or plain ASE with `input_data={'calculation': 'relax'}` and read the last image.
- ASE appends `-in espresso.pwi` to the command; QE parallel flags can be put in the command
  string (`"srun pw.x -nk 4"`), although the ASE docs say this is not supported.
- `kspacing` in ASE has no 2 pi factor (not VASP's KSPACING).
- Energies in eV, forces in eV/A (ASE units); QE outputs stay in Ry/bohr.

## Plain-ASE fallback (per job)
```python
from ase.io import read, write
from ase.calculators.espresso import Espresso, EspressoProfile
prof = EspressoProfile(command="srun pw.x -nk 4", pseudo_dir="/path/to/pseudo")
atoms = read("struct.cif")
pseudos = {"Si": "Si.pbe-n-rrkjus_psl.1.0.0.UPF"}
base = dict(prefix="si", outdir="./tmp", ecutwfc=30, ecutrho=240)
# scf
atoms.calc = Espresso(profile=prof, pseudopotentials=pseudos, kpts=(6, 6, 6),
                      input_data={**base, "calculation": "scf", "tprnfor": True, "tstress": True},
                      directory="scf")
e = atoms.get_potential_energy()
# nscf on a denser mesh (same outdir, run in a directory that sees ./tmp)
write("nscf/espresso.pwi", atoms, format="espresso-in", pseudopotentials=pseudos,
      kpts=(12, 12, 12), input_data={**base, "calculation": "nscf", "nbnd": 16,
                                     "occupations": "tetrahedra_opt"})
# band path: kpts=atoms.cell.bandpath("LGXKG", npoints=100) writes K_POINTS crystal_b
```
- vc-relax: pw.x `calculation='vc-relax'` (input_data) or ASE `FrechetCellFilter` with an
  optimiser.
- dos.x, projwfc.x, pp.x, bands.x, q2r.x, matdyn.x, dynmat.x: write the namelist with
  `ase.io.espresso.write_fortran_namelist(fd, input_data, binary="dos")` (also "projwfc", "pp",
  "bands", "matdyn", "dynmat"; check `ase.io.espresso_namelist.keys` for your version) and run
  the executable by `subprocess`.
- ph.x: `ase.io.espresso.write_espresso_ph(fd, input_data, qpts=...)` and `read_espresso_ph(fd)`
  (q-points, frequencies, modes, dielectric tensor, Born charges).
- hp.x, neb.x, pw2wannier90.x, wannier90.x: no ASE writers; use the templates of this skill.
- Reading results: `read("x.pwo", format="espresso-out", index=":")` gives every ionic step.
