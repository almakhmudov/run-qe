# Jobs: nscf, band structure, DOS, PDOS and Lowdin charges

Templates: `pw_nscf.in`, `pw_bands.in`, `bands.in`, `dos.in`, `projwfc.in`.

Chains (same prefix/outdir):
- DOS: `pw.x` scf, then `pw.x` nscf on a denser uniform mesh (`occupations='tetrahedra_opt'` or
  smearing, enough `nbnd`), then `dos.x`.
- PDOS and Lowdin charges: scf, nscf, then `projwfc.x` (writes `filpdos.pdos_tot`,
  `filpdos.pdos_atm#N(El)_wfc#M(l)` and Lowdin charges in its standard output).
- Bands: scf, then `pw.x` with `calculation='bands'` and a path (`K_POINTS crystal_b` or
  `tpiba_b`), then `bands.x` (`filband`) and `plotband.x` or your own plotting.

Notes
- In non-scf runs atomic positions and cell are read from the scf save directory, not from the
  input; the input must still be complete and consistent.
- projwfc.x needs pseudo-atomic wavefunctions (`PP_CHI`) in every UPF. Original SG15 ONCV files
  have none (`number_of_wfc="0"`); PseudoDojo, PSlibrary and SSSP files normally have them.
  Check with `scripts/pp_info.py`. (In UPF v2, `has_wfc` refers to all-electron/PAW
  wavefunctions, not to PP_CHI.)
- If projwfc.x stops on a symmetry error after an nscf with symmetry, rerun the nscf with
  `nosym=.true.`.
- "too many bands are not converged" in nscf/bands: the threshold comes from `conv_thr`; loosen
  it (about 1e-6 to 1e-8) and reduce `nbnd` to what is needed.
- High-symmetry points depend on your lattice-vector convention. For a hexagonal cell with
  60-degree lattice vectors K is (2/3, 1/3, 0) in crystal coordinates of the reciprocal vectors
  in one convention and (1/3, 1/3, 0) in the 120-degree convention; a wrong K silently misses the
  extremum. Generate paths with a tool (seekpath, ASE `bandpath`) for your actual cell.
- Spin-polarised (LSDA) runs: the k-point list is doubled internally; in pp.x
  `plot_num=7` the spin-down k-points follow the spin-up ones: with N k-points per spin, spin-down point j has `kpoint = N + j`.
- bands.x stops after fixed-magnetisation runs ("The bands code with constrained magnetization
  has not been tested", both versions); read the eigenvalues from the pw.x bands output or the
  XML instead.
- Hybrid functionals: 6.8 forbids nscf/bands; 7.x allows them but validate them, and Wannier
  interpolation (see `wannier.md`) is the robust route. projwfc.x and pp.x work after a hybrid
  scf on the scf mesh (broaden more than a dense PBE nscf, and broaden both the same way before
  comparing).
