# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]
### Added
- `CITATION.cff` and Zenodo DOI badge (concept DOI 10.5281/zenodo.24841665, all versions;
  version 0.1.0: 10.5281/zenodo.24841666).

## [0.1.0] - 2026-12-04
### Added
- SKILL.md workflow: clarify job, choose route (direct QE or ASE/ase-cli-tools), detect version,
  choose functional and pseudopotentials (download only after approval, then verify), write
  inputs, pre-flight checks, run command or SLURM script, parse output, troubleshoot.
- Keyword tables for pw.x, ph.x, q2r.x, matdyn.x, dynmat.x, dos.x, projwfc.x, bands.x, pp.x, hp.x,
  neb.x (QE 6.8 and 7.5) and pw2wannier90.x (7.5; 6.8 from the Fortran namelist), with a version
  diff and lists of undocumented-but-read variables.
- References: version differences, job guides, Wannier, pseudopotentials, SLURM, ASE route,
  errors with source locations.
- Scripts: check_input.py, parse_output.py, make_slurm.py, pp_info.py, record_learning.py.
- Templates for all typical jobs, a Wannier chain and SLURM notes.
- Tools to regenerate the tables for a new QE version; pytest suite and GitHub Actions workflow.
- MIT licence.

### Fixed during review (before the first push)
- `check_input.py`: neb.x image separators (`FIRST_IMAGE`, `LAST_IMAGE`, ...) were read as card
  lines, so valid NEB inputs failed; every image is now checked against `nat`. Unfilled template
  placeholders give one clear FAIL (`--allow-placeholders` to check templates). Missing input files
  give a FAIL instead of a traceback.
- `make_slurm.py`: malformed `--step` values (spaces, leading `-`) are rejected instead of
  producing a broken script.
- `parse_output.py`: the routine "Threshold (ethr) on eigenvalues was too large" message is INFO.
- References: `pp.x plot_num=11` does include the dipole sawtooth when the scf used
  `tefield`/`dipfield`; pw2wannier90.x accepts pools in 7.5 (not with `wan_mode='library'` or Gamma
  tricks); the `assume_isolated='2D'`/ESM Gamma-tricks fixes are in 7.3.1; PAW is also excluded
  for noncollinear hybrids; hp.x 7.x writes `HUBBARD.dat`; QE 6.8 does read `&FCP`.
