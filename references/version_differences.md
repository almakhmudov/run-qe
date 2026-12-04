# QE 6.8 versus 7.5: differences that change what you write or what runs

Sources: the `INPUT_*.def` files, namelist readers and `Doc/release-notes` of the QE 6.8
and 7.5 source trees (diff in `data/keywords_diff_6.8_7.5.json`), checked against the
code paths named below. Line numbers are approximate and differ between point releases.
The online documentation at quantum-espresso.org describes 7.5 only.

## Detect the version first

- `pw.x` prints `Program PWSCF v.X.Y starts on ...` at the top of every output; the
  same pattern holds for `PHONON`, `PPACF`, `PROJWFC`, `HP`, `NEB`. `parse_output.py`
  and `check_input.py --qe-output old.out` read it.
- Without an old output: run `echo | pw.x 2>&1 | head -20` (pw.x prints the header,
  then stops on the empty input), or `pw.x -h` on some builds. ASE:
  `EspressoProfile(...).version()` does the same.
- Versions other than 6.8 and 7.5: use the 6.8 tables for 6.x and the 7.5 tables for
  7.x, and expect small differences (see the release notes list below).

## Input syntax

| Topic | 6.8 | 7.5 |
|---|---|---|
| DFT+U | `lda_plus_u`, `lda_plus_u_kind`, `Hubbard_U(i)`, `Hubbard_J0(i)`, `Hubbard_V(i,j,k)`, `U_projection_type` in `&SYSTEM` | **HUBBARD card** (since 7.1): `HUBBARD (ortho-atomic)` then lines such as `U Fe-3d 5.0`, `V Fe-3d O-2p 1 2 0.5`. Old keywords make pw.x stop with "DFT+Hubbard input syntax has changed since v7.1" (`Modules/read_namelists.f90`). New `Hubbard_occ(ityp,i)` overrides initial occupations. 7.5 adds orbital-resolved DFT+U and `wf` (Wannier-function) projectors |
| Diagonalisation | `david`, `cg`, `ppcg`, `paro` | adds `rmm-davidson`, `rmm-paro`; `ppcg` is still listed in INPUT_PW but `PW/src/input.f90` stops: "PPCG diagonalization not supported anymore (Dec. 2024)" |
| vdW names | `vdw_corr='many-body dispersion'` | renamed `'mbd'` / `'many-body-dispersion'` |
| `tot_magnetization` | unset marker -1; only positive values allowed | unset marker -10000; negative values allowed |
| `cell_dofree` | standard set | adds `'a'`, `'b'`, `'c'`, `'fixa'`, `'fixb'`, `'fixc'` |
| `disk_io` | `high`, `medium`, `low`, `nowf`, `none` | adds `minimal` |
| `ion_dynamics` / `ion_temperature` | | adds `fire`, `velocity-verlet`; `nose` thermostat with `nhpcl`, `nhptyp`, `nhgrp`, `fnhscl`, `ndega`, `fnosep` |
| `ADDITIONAL_K_POINTS` | accepts `gamma` | `gamma` removed |
| New namelists/cards | | `&RISM` (DFT+RISM, 7.1), `SOLVENTS`, `HUBBARD` |
| New pw.x keywords | | `twochem`, `nbnd_cond`, `nelec_cond`, `degauss_cond` (two chemical potentials); `exx_maxstep`; `diago_rmm_conv`, `diago_rmm_ndim`, `diago_gs_nblock`; `nextffield`; `pol_type`, `sic_gamma`, `sic_energy`; `sci_vb`, `sci_cb`; `dmft`, `dmft_prefix`; `fire_*` |
| pw2wannier90.x | no INPUT doc; namelist has `regular_mesh` | documented; adds `atom_proj*`, `irr_bz`, `reduce_unk_factor`; `regular_mesh` removed |
| ph.x | | adds `lmultipole`, `kx/ky/kz` (read, partly undocumented) |
| matdyn.x | | adds `remove_interaction_blocks` and a few documented keywords; see `keywords_matdyn.md` |
| hp.x | | three more documented keywords; see `keywords_hp.md` |

`scripts/check_input.py --version 6.8|7.5` flags each of these.

## What runs

| Feature | 6.8 | 7.5 |
|---|---|---|
| Hybrid functional with `calculation='nscf'` or `'bands'` | stops: "hybrid XC not allowed in non-scf calculations" (`PW/src/setup.f90`) | allowed since 7.0: the ACE operator is read from the scf save directory (QE test-suite `pw_workflow_exx_nscf`). The user guide still says it is not implemented; validate against scf eigenvalues before trusting it. Wannier interpolation is the robust route in both |
| ph.x with Grimme D3 | stops: "The phonon code with Grimme's D3 is not yet available" | allowed (check commented out) |
| ph.x DFPT+U | `U_projection` must be `atomic`, `lda_plus_u_kind = 0` | `Hubbard_projectors` must be `atomic`; no two channels per type; no noncollinear magnetism with U |
| Automatic parallel parameters | none | since 7.1 pw.x picks `-nk`, `-nt`, `-nd` itself when none is given |
| `bfgs` failure report | prints "bfgs converged" even after two trust-radius resets | prints "bfgs failed after N scf cycles and M bfgs steps, convergence not achieved" |
| Wannier90 bundled (`external/wannier90`) | 3.1.0 | 3.1.0 (Wannier90 4.x is a separate install; check that your `pw2wannier90.x` and `wannier90.x` agree on the file formats) |
| Command line | `-pd` works; the alias `-use_pd` is broken (typo in `command_line_options.f90`) | both work |
| Radial integration | | Simpson rule changed for even grids (7.5): tiny total-energy shifts against older versions; do not mix versions within one energy difference |

## Release notes 7.0 to 7.5 worth knowing (from `Doc/release-notes`)

- 7.0: hybrid vdW-DF functionals; RMM-DIIS; `projwfc.x` can project on a local basis.
- 7.1: new DFT+Hubbard syntax; DFT+RISM; automatic parallel parameters; Berry-phase factor
  bug fixed (present since 6.6); ADDITIONAL_K_POINTS fixed.
- 7.2: neb.x could not read the HUBBARD card in 7.1 (fixed); fully relativistic PPs generated
  with QE 6.7 to 7.1 may carry a wrong `PP_AEWFC_rel` tag; non-converged SCF did not always
  exit with a non-zero code since 7.0 (fixed): do not rely on the exit code alone, grep the
  output (`parse_output.py`).
- 7.3: noncollinear DFT+U+V (Dudarev); PSML support (experimental); `iprint`/`disk_io`
  changes.
- 7.3.1 (fixes): `assume_isolated='2D'` gave wrong results with Gamma tricks in all earlier
  versions; `assume_isolated='esm'` gave bad forces with Gamma tricks; `assume_isolated='mt'`
  gave bad phonon frequencies since 6.2.
- 7.4: constraint `lambda` for `fixed_magnetization` changed; symmetry by species labels
  (`symmetry_with_labels`); spin-flip symmetries.
- 7.5: orbital-resolved DFT+U; Wannier functions as Hubbard projectors; PPCG removed;
  NVT/NPT Nose-Hoover MD; changed Simpson integration.
- 6.8 known problems (from the 7.0 notes): electron-phonon broken for noncollinear/SOC;
  some variable-cell runs with hybrids misbehave; ELF wrong for spin-unpolarised cases (fixed
  in 7.0).

## ASE versions

ase-cli-tools pins ASE 3.29; ASE 3.30.0 was released on 27 November 2026 (needs Python 3.11+).
See `ase_route.md`.
