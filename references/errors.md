# Common QE errors: where they come from, why, and what to do

QE stops with a block like

```
 %%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
     Error in routine cdiaghg (12):
     S matrix not positive definite
 %%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
     stopping ...
```

(`UtilXlib/error_handler.f90`), writes a `CRASH` file in the run directory, and does not print
`JOB DONE`. The number in brackets is an error code (often an index: band, k-point, atom,
species). `parse_output.py` extracts the block and points here. Non-fatal messages appear as
`Message from routine X:` and are listed as warnings.

Source locations are for 7.5 (6.8 in brackets where it differs); search the message text if
your version differs.

## Diagonalisation and SCF

| Message | Source | Usual cause | Fix |
|---|---|---|---|
| `cdiaghg (N): S matrix not positive definite` / `problems computing cholesky` / `rdiaghg` | `LAXlib/cdiaghg.f90:167` (6.8: :157), `LAXlib/ptoolkit.f90` (parallel) | overlapping atoms or a broken cell; a pseudopotential with a ghost state or a non-positive US augmentation charge; numerical failure of the dense eigensolver (rare; more frequent with many MPI ranks on a tiny problem or buggy linear-algebra libraries) | check the geometry (`check_input.py` flags atoms closer than 0.5 A); try `diagonalization='cg'` or `'paro'`; use pools (`-nk`) instead of many ranks per pool for small cells; switch off `-nd`; try another PP for the suspect element |
| `cdiaghg: eigenvectors failed to converge` | `LAXlib/cdiaghg.f90:169` | as above | as above |
| `c_bands: too many bands are not converged` | `PW/src/c_bands.f90:323` (6.8: :303) | in nscf/bands runs the diagonalisation threshold is derived from `conv_thr`; a very tight `conv_thr` (1e-10 or below) or too many empty bands makes Davidson fail | for nscf/bands set `conv_thr` around 1e-6 to 1e-8 (scaled to the system), reduce `nbnd` to what you need, or `diago_full_acc=.false.`; try `diagonalization='cg'` |
| `N eigenvalues not converged` (warning) | `c_bands` | harmless when it appears in early SCF steps | worry only if it persists in the last SCF iterations |
| `convergence NOT achieved after N iterations: stopping` | `PW/src/electrons.f90` (format 9120) | metallic or nearly metallic system treated with fixed occupations; charge sloshing in long cells or slabs; magnetic system with poor starting moments; too high `mixing_beta` | for metals use smearing and extra bands; `mixing_beta` 0.3 to 0.1; `mixing_mode='local-TF'` for slabs and surfaces; increase `mixing_ndim`; better `starting_magnetization`; increase `electron_maxstep`. Never feed an unconverged density to later steps (the generated SLURM scripts stop the chain) |
| `charge is wrong: smearing is needed` | `PW/src/electrons.f90:1126` (6.8: :943) | a metal (or an open-shell system) with `occupations='fixed'` | `occupations='smearing'` with `degauss`; or fix `tot_magnetization` for a spin-polarised insulator |
| `smearing requires a value for gaussian broadening (degauss)` | `PW/src/set_occupations.f90:46` | `occupations='smearing'` without `degauss` | set `degauss` (for example 0.005 to 0.02 Ry, converge it) |
| `cannot bracket Ef` (warning or error) | `PW/src/efermig.f90` | wrong electron count, too few bands, Methfessel-Paxton with very few k-points | add bands; Marzari-Vanderbilt (`'mv'`) or Gaussian smearing; more k-points |
| `too few bands` / `too few spin up bands` | `PW/src/setup.f90:395` | `nbnd` smaller than the number of occupied states | remove `nbnd` or raise it |
| `negative rho (up, down): x y` (warning) | `PW/src/v_of_rho.f90` | normal with core corrections or US/PAW | ignore unless of order 0.1 or growing; raise `ecutrho` |

## Geometry, cell and symmetry

| Message | Source | Usual cause | Fix |
|---|---|---|---|
| `check_atoms: atoms #i and #j overlap!` (the "wrong atomic coordinates" case) | `PW/src/lchk_tauxk.f90` | two atoms (or an atom and a periodic image) closer than allowed: wrong units in ATOMIC_POSITIONS (angstrom given as bohr or alat), wrong cell, duplicated atoms | check the units after ATOMIC_POSITIONS and the cell; visualise; `check_input.py` catches obvious cases |
| `invalid lattice parameters ( celldm or a )` | `Modules/read_namelists.f90` | ibrav needs celldm(1) or A | give celldm(1) (bohr) or A (angstrom), not both |
| `wrong number of columns in ATOMIC_POSITIONS` | `Modules/read_cards.f90` | rows must have 4 columns, or 7 with if_pos flags | fix the row; no units on the row |
| symmetry warnings, fewer symmetries than expected | `PW/src/symm_base.f90` (`accep = 1e-5`) | positions not precise to 1e-5; fractional translations incompatible with the FFT grid; a supercell ("fractional translations are disabled") | give positions with enough digits; use `ibrav` and Wyckoff positions; accept it, or set `use_all_frac` (not with hybrids) |
| `checkallsym: not orthogonal operation` in vc-relax | `PW/src/symm_base.f90` | the cell distorts during vc-relax | restart from the last cell; `cell_dynamics='damp-w'`; start from a slightly distorted cell |
| `Not enough space allocated for radial FFT` (vc-relax) | `PW/src/scale_h.f90` | the cell grew more than `cell_factor` allows | increase `cell_factor` (for example 2.0) |
| `bfgs failed after N scf cycles` (7.5) / `history already reset at previous step: stopping` | `Modules/bfgs_module.f90` (infomsg, not fatal) | forces and energy inconsistent: noise from loose `conv_thr`, egg-box effect, flat surface | tighten `conv_thr` (1e-8 to 1e-10 x atoms), raise `ecutrho`; restart from the last geometry; check that `etot_conv_thr`/`forc_conv_thr` are not tighter than the numerical noise |
| `The maximum number of steps has been reached` | `PW/src/move_ions.f90` | `nstep` too small | continue from the last positions (copy from the output) with a fresh run |

## Spin, SOC and DFT+U

| Message | Source | Fix |
|---|---|---|
| `some starting_magnetization MUST be set` | `PW/src/input.f90:1508` | `nspin=2` needs `starting_magnetization(i)` non-zero for at least one species, or `tot_magnetization`, or fixed occupations with `tot_magnetization` |
| `noncolin .and. nspin==2 are conflicting flags` | `PW/src/input.f90:740` | noncollinear runs use `noncolin=.true.`, not nspin |
| `fixed occupations and lsda need tot_magnetization` | `PW/src/input.f90:797` | add an integer `tot_magnetization` or use smearing |
| `tot_magnetization only takes positive values` (6.8) | `PW/src/input.f90` | 6.8 only; 7.5 allows negative values |
| `spin orbit requires a non collinear calculation` | `PW/src/setup.f90:287` | `lspinorb=.true.` needs `noncolin=.true.` |
| `Spin-orbit calculations require at least one spin-orbit pseudo` | `PW/src/setup.f90:314` | use fully relativistic (FR, `rel-`) PPs; `pp_info.py` shows FR/SR |
| `DFT+Hubbard input syntax has changed since v7.1` | `Modules/read_namelists.f90:1810` | convert to the HUBBARD card (`jobs_dftu_hp.md`) |
| `card_hubbard: ...` (many) | `Modules/read_cards.f90` (7.x) | the HUBBARD card needs a projector type, labels matching ATOMIC_SPECIES and a manifold such as `Fe-3d`; ATOMIC_SPECIES must come before HUBBARD |

## Pseudopotentials and functionals

| Message | Source | Fix |
|---|---|---|
| `readpp: file X not found` | `Modules/read_pseudo.f90:115` | wrong `pseudo_dir` or file name (case matters); `$ESPRESSO_PSEUDO`, then `$HOME/espresso/pseudo/` are the defaults |
| `readpp: inconsistent DFT read from PP files` | `Modules/read_pseudo.f90:226` | PPs generated with different functionals; use one library and functional, or set `input_dft` deliberately |
| `set_dft: conflicting values for iexch/icorr/igcx` | `Modules/funct.f90` | `input_dft` and the PP functional disagree in a way QE refuses |
| `Meta-GGA not implemented with USPP/PAW` | `PW/src/setup.f90:124` | use NC PPs |
| `forces for hybrid functionals + US/PAW not implemented` | `PW/src/setup.f90:151` | hybrid relaxations need NC PPs (or relax at GGA, hybrid single point) |
| `Noncolinear hybrid XC for USPP not implemented` | `PW/src/setup.f90:153` | NC PPs |
| `hybrid XC not allowed in non-scf calculations` (6.8) | `PW/src/setup.f90:143` | 6.8: Wannier interpolation; 7.x allows nscf |
| `stress for hybrid functionals not available with pools` | `PW/src/input.f90` / `exx.f90` | run vc-relax/stress with hybrids without `-nk` |
| `vcut_init: non-orthorombic case untested` (6.8) / `'vcut' Coulomb cutoff with non-orthogonal axis untested` (7.5) | `Modules/coulomb_vcut.f90:81` | `exxdiv_treatment='vcut_ws'`/`'vcut_spherical'` only for orthogonal cells; use `gygi-baldereschi` with `x_gamma_extrapolation=.true.` |
| `EXX: WARNING: q-point mesh has been updated!` | `PW/src/exx_base.f90` | the requested `nqx` is incompatible with the k-mesh and was changed; read the printed `EXX: q-point mesh` and set a compatible mesh |

## Files, restart and I/O

| Message | Source | Fix |
|---|---|---|
| `could not find namelist &X` | `Modules/read_namelists.f90:2588` | namelist missing, misspelled, out of order, or a previous namelist not closed with `/`; `&IONS` needed for relax/md, `&CELL` for vc-* |
| `error reading namelist` | `Modules/read_namelists.f90` | a misspelled keyword, wrong value type, `#` comment inside a namelist (use `!`), CRLF line endings or curly quotes, missing newline after the final `/` |
| `bands or non-scf calculation not possible: needed files are missing` | `PW/src/input.f90:129` | the scf `outdir`/`prefix` do not match, or the save directory was deleted |
| `davcio`, `error opening file`, `error writing` | `Modules/io_files.f90` | disk full or quota, non-writable `outdir`, flaky network file system, two jobs sharing the same `outdir` and `prefix` (never do this), a restart with a different number of processes |
| `cannot recover` / `error reading recover file` (ph.x) | `PHonon/PH` | remove the recover files in `outdir/_ph0` or rerun from scratch; restart only works after a clean stop |
| `Gamma-only calculations not allowed with pools` | `PW/src/setup.f90:726` | drop `-nk` for `K_POINTS gamma` runs |
| `pools with no k-points not allowed for hybrid functionals` | `PW/src/setup.f90:729` | fewer pools than k-points |
| run killed, no error block, no `JOB DONE` | | wall time or memory limit; check the scheduler log; `max_seconds` slightly below the wall time gives a clean stop and a restartable run |

## Phonons (ph.x)

| Message | Source | Fix |
|---|---|---|
| `The phonon code with US-PP and raman or elop not yet available`, `...paw and raman...` | `PHonon/PH/phq_readin.f90` | Raman and electro-optic need NC PPs |
| `The phonon code with hybrid functionals / meta-GGA / TS-vdW is not yet available` | same | not supported in either version |
| `The phonon code is not working after vc-relax` | same | rerun a plain scf in the relaxed cell, then ph.x |
| `cannot start from pw.x data file using Gamma-point tricks` | same | the scf must not use `K_POINTS gamma` (ASE writes that when no k-points are given) |
| `The phonon code with this Hubbard projectors type is not implemented` (7.5) | same | DFPT+U only with `atomic` projectors |
| `Electron-phonon only for metals`, `lraman ... noncolin not programmed` | same | as stated |
| `Wrong degeneracy` / symmetry errors | | positions close to, but not exactly on, symmetric sites; symmetrise the structure, use `ibrav` and Wyckoff positions |

## Wannier (pw2wannier90.x)

| Message | Fix |
|---|---|
| `Wrong number of k-points` / `problems with k-points` (`read_nnkp`) | the nscf k-list must be exactly the `mp_grid` list of the .win file, full grid, no symmetry reduction: `nosym=.true.`, `noinv=.true.` and an explicit list (Wannier90 `utility/kmesh.pl`) |
| `Spinorbit without spinor=T` | set `spinors = .true.` in the .win for noncollinear/SOC runs |
| pools with `wan_mode='library'`, gamma-only with pools / noncolin / SCDM | not allowed: run pw2wannier90.x without `-nk` |
| `irr_bz and ... not implemented` (7.5) | `irr_bz` only for amn/mmn/eig |
| out of memory | fewer MPI ranks, or a full node with fewer ranks; write fewer optional files (`write_unk=.false.`) |
