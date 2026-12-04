# Wannier interpolation (pw.x, pw2wannier90.x, wannier90.x)

Templates: `templates/wannier/`. Chain (same prefix/outdir; seedname = the .win file stem):

1. `pw.x` scf.
2. `pw.x` nscf on the full uniform grid: `nosym=.true.`, `noinv=.true.`, explicit k-list equal to
   the .win `kpoints` block (Wannier90 `utility/kmesh.pl n1 n2 n3` for pw.x and
   `kmesh.pl n1 n2 n3 wannier` for the .win), `nbnd` = `num_bands` plus excluded bands.
   After a hybrid scf, `open_grid.x` can unfold the scf wavefunctions to the full grid instead of
   an nscf (6.8 has no hybrid nscf).
3. `wannier90.x -pp seed` writes `seed.nnkp` (also forced by `postproc_setup`).
4. `pw2wannier90.x -input seed.pw2wan` writes `seed.mmn`, `seed.amn`, `seed.eig`
   (and `UNK*` with `write_unk`, `.spn` with `write_spn` for noncollinear runs).
5. `wannier90.x seed` writes `seed.wout`, `seed_band.dat`/`.gnu` with `bands_plot`.

.win essentials: `num_wann`, `num_bands` (default num_wann), `exclude_bands` (for example
semicore states), `projections` block or `auto_projections=.true.` (SCDM), `mp_grid` and
`kpoints`, `unit_cell_cart`, `atoms_frac`/`atoms_cart`, disentanglement windows
`dis_win_min/max` (outer) and `dis_froz_min/max` (inner, frozen; set it below the region where
unwanted bands enter), `dis_num_iter`, `num_iter` (0 gives projected, not maximally localised,
functions), `bands_plot` with `kpoint_path`, `spinors=.true.` for noncollinear/SOC, `use_ws_distance`
(default true since 3.0, smoother interpolation).

pw2wannier90.x: `spin_component='up'`/`'down'` for collinear spin (two runs, two seednames),
`'none'` otherwise; SCDM projections `scdm_proj=.true.` with `scdm_entanglement='isolated'`
(isolated groups, for example the occupied manifold or separated in-gap levels), `'erfc'` or
`'gaussian'` (entangled, with `scdm_mu`, `scdm_sigma`). 7.5 adds `atom_proj` (projections from the
PP wavefunctions; PPs need PP_CHI), `irr_bz`, `reduce_unk_factor`; 6.8 has no INPUT doc and still
reads `regular_mesh`. Restrictions: 6.8 stops with any pools ("pools not implemented"); 7.5 accepts pools except with
`wan_mode='library'`; no gamma-only with pools,
noncolin or SCDM; noncollinear requires `spinors=.true.` in the .win.

Versions
- QE 6.8 and 7.5 both bundle Wannier90 3.1.0 under `external/wannier90` (built with
  `make w90`). Wannier90 4.0.x (latest 4.0.4, LGPL, new library interface) is a separate
  install; the file interface (.nnkp, .amn, .mmn, .eig) is what pw2wannier90 uses, so a 4.x
  wannier90.x normally works with either QE's pw2wannier90.x, but check `seed.wout` warnings and
  the Wannier90 release notes for your pair. (UNVERIFIED by a run here.)
- SCDM in Wannier90 needs pw2wannier90 from QE 6.4 or later; SCDM for spinors since W90 3.1.0.

Practical lessons
- Validate the interpolation: band energies at mesh points must match the pw.x eigenvalues;
  compare the interpolated top of the valence manifold with the scf VBM. A mismatch at an extremum
  may mean the true extremum lies off the mesh rather than a bad interpolation.
- Entangled conduction bands mixed with vacuum/nearly-free-electron states (2D sheets) are hard:
  SCDM erfc may fail and exhaust memory; show such states only at computed k-points.
- pw2wannier90.x and open_grid.x are memory-hungry with many bands: use fewer MPI ranks or a full
  node with fewer ranks; keep the scf save directory until the Wannier steps are done.
- Validate the whole route at GGA against direct pw.x bands before using it for hybrids.
